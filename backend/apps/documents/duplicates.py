"""
Possible duplicate transactions (L4). The same FILE is never stored twice (SourceFile is unique
per user + SHA-256). This finds the same TRANSACTION in a different file: a scan and the PDF of
one invoice, or an invoice sent twice. Same user only.

A document is a possible duplicate of an OLDER document of the same user when all three match:
    seller  (tax ID, or the company name when a tax ID is missing on either side)
    number  (ignoring case, spaces, dashes, dots and slashes)
    total   (to the cent)
It is only flagged (a warning, and bulk approve skips it). Nothing is deleted or merged.
"""

from __future__ import annotations

import re
import unicodedata

from . import tax_ids
from .models import Document, Extraction


def _number(value) -> str:
    return re.sub(r"[\s\-./_#]", "", str(value or "")).upper()


def _name(value) -> str:
    text = unicodedata.normalize("NFC", str(value or "")).casefold()
    return re.sub(r"[\W_]+", "", text)


def _seller_matches(a: dict, b: dict) -> bool:
    ta = a.get("seller_tax_id") or a.get("seller_gstin")
    tb = b.get("seller_tax_id") or b.get("seller_gstin")
    if ta and tb:
        return tax_ids.compact(ta) == tax_ids.compact(tb)
    na, nb = _name(a.get("seller_name")), _name(b.get("seller_name"))
    return bool(na) and na == nb


def find_duplicate(document: Document, data: dict) -> Document | None:
    """The oldest earlier document of the same user with the same seller, number and total."""
    number, total = _number(data.get("number")), data.get("total")
    if not number or total is None:
        return None
    candidates = (
        Extraction.objects.filter(document__user_id=document.user_id, document__created_at__lt=document.created_at)
        .exclude(document_id=document.pk)
        .select_related("document__source_file")
        .order_by("document__created_at")
    )
    for other in candidates:
        theirs = other.data or {}
        if (
            theirs.get("total") is not None
            and abs(float(theirs["total"]) - float(total)) < 0.005
            and _number(theirs.get("number")) == number
            and _seller_matches(data, theirs)
        ):
            return other.document
    return None


def warning(original: Document) -> str:
    when = original.created_at.strftime("%d %b %Y")
    return (
        f"Possible duplicate: the same seller, invoice number and total are already in "
        f"'{original.source_file.filename}' (added {when}). Check before you approve both."
    )
