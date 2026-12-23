"""
D6: download the extracted values as Excel (.xlsx, openpyxl) or CSV.
L6: columns for every country (country, language, tax IDs with their check, one column per tax type
from rules/taxes.json, total tax) and a "Tax lines" sheet. The old Indian columns (GSTIN, CGST, SGST,
IGST, Cess) and every old column title are kept, so existing Excel sheets and imports keep working.
Amounts are never converted: each row is in its own currency.

Excel: sheets "Documents" (one row per invoice / receipt), "Line items" and "Tax lines".
CSV:   one file per table, chosen with table=documents, table=items or table=taxes.

Text that starts with = + - @ is written as plain text, never as a formula, so a
value copied from an invoice cannot run anything in Excel ("CSV injection").
"""

import csv
import io
from dataclasses import dataclass
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import extraction, tax_ids
from . import rules as rule_files
from .extraction import DOC_TYPES
from .models import Document, DocumentStatus

MONEY = "#,##0.00"
DATE = "DD-MM-YYYY"


@dataclass
class Column:
    title: str
    get: callable
    kind: str = "text"  # text | money | number | date
    width: int = 14


def _d(key):
    return lambda doc, data: data.get(key)


def _src(attr):
    def get(doc, data):
        value = doc.source_file
        for part in attr.split("."):
            value = getattr(value, part, None) if value is not None else None
        return value

    return get


def _tax_id(side, part):
    """part: value | name | check. The check is offline: format and check digit only."""

    def get(doc, data):
        value = data.get(f"{side}_tax_id") or data.get(f"{side}_gstin")
        if not value:
            return None
        if part == "value":
            return value
        status = tax_ids.check(value, doc.country or None)
        return status["name"] if part == "name" else check_text(status)

    return get


def check_text(status: dict) -> str:
    """Same words as the review screen. The official register is never checked (it would need the internet)."""
    fmt = "format OK" if status.get("format") else "format wrong"
    digit = {True: "check digit OK", False: "check digit wrong", None: "no check digit"}[status.get("checksum")]
    return f"{fmt}; {digit}; official register not checked"


def _tax_sum(codes):
    """Sum of the tax lines of these types (None when there is none)."""

    def get(doc, data):
        amounts = [t.get("amount") for t in _lines(data) if t.get("type") in codes and t.get("amount") is not None]
        return round(sum(amounts), 2) if amounts else None

    return get


def _lines(data: dict) -> list[dict]:
    """Tax lines; documents read before L4 get them from their CGST / SGST / IGST / Cess values."""
    if "tax_lines" not in data:
        data = {**data}
        extraction.sync_taxes(data, lines_win=False)
    return data.get("tax_lines") or []


def _included(doc, data):
    lines = [t for t in _lines(data) if t.get("amount") is not None]
    if not lines:
        return None
    return (
        "Yes" if all(t.get("included") for t in lines) else "Partly" if any(t.get("included") for t in lines) else "No"
    )


def _duplicate(doc, data):
    first = doc.extraction.duplicate_of
    return f"Possible duplicate of {first.source_file.filename}" if first is not None else None


def document_columns() -> list[Column]:
    """Built each time: the tax columns follow rules/taxes.json (an added tax type gets its own column)."""
    taxes = rule_files.get().taxes
    other_types = [t for t in taxes.types if not t.indian_field]
    tax_columns = [
        Column("Other tax" if t.code == "OTHER" else t.code, _tax_sum({t.code}), "money", 11) for t in other_types
    ]
    return [
        Column("Type", lambda doc, data: DOC_TYPES.get(doc.document_type, doc.get_document_type_display()), width=17),
        Column("Number", _d("number"), width=20),
        Column("Date", _d("date"), "date", 12),
        Column("Due date", _d("due_date"), "date", 12),
        Column("Country", lambda doc, data: doc.country or None, width=8),
        Column("Language", lambda doc, data: doc.language or None, width=9),
        Column("Seller", _d("seller_name"), width=30),
        Column("Seller tax ID", _tax_id("seller", "value"), width=18),
        Column("Seller tax ID type", _tax_id("seller", "name"), width=24),
        Column("Seller tax ID check", _tax_id("seller", "check"), width=30),
        Column("Seller GSTIN", _d("seller_gstin"), width=18),
        Column("Buyer", _d("buyer_name"), width=30),
        Column("Buyer tax ID", _tax_id("buyer", "value"), width=18),
        Column("Buyer tax ID type", _tax_id("buyer", "name"), width=24),
        Column("Buyer tax ID check", _tax_id("buyer", "check"), width=30),
        Column("Buyer GSTIN", _d("buyer_gstin"), width=18),
        Column("Place of supply", _d("place_of_supply"), width=18),
        Column("Currency", _d("currency"), width=9),
        Column("Taxable value", _d("taxable_value"), "money"),
        Column("CGST", _d("cgst"), "money", 11),
        Column("SGST", _d("sgst"), "money", 11),
        Column("IGST", _d("igst"), "money", 11),
        Column("Cess", _d("cess"), "money", 10),
        *tax_columns,
        Column("Total tax", _tax_sum({t.code for t in taxes.types}), "money", 12),
        Column("Tax included in prices", _included, width=10),
        Column("Round off", _d("round_off"), "money", 10),
        Column("Total", _d("total"), "money"),
        Column("Against invoice", _d("against_invoice"), width=20),
        Column("Payment mode", _d("payment_mode")),
        Column("Payment reference", _d("payment_reference"), width=20),
        Column("Checked", lambda doc, data: "Yes" if doc.status == DocumentStatus.APPROVED else "No", width=9),
        Column("Possible duplicate", _duplicate, width=30),
        Column("Warnings", lambda doc, data: " ".join(doc.extraction.warnings or []), width=40),
        Column("File", _src("filename"), width=28),
        Column("Email from", _src("email_message.sender"), width=28),
        Column("Email subject", _src("email_message.subject"), width=30),
        Column("Email date", lambda doc, data: _email_date(doc), "date", 12),
        Column("Document ID", lambda doc, data: str(doc.pk), width=38),
    ]


ITEM_COLUMNS = [
    Column("Number", lambda doc, data, item, n: data.get("number"), width=20),
    Column("Date", lambda doc, data, item, n: data.get("date"), "date", 12),
    Column("Seller", lambda doc, data, item, n: data.get("seller_name"), width=30),
    Column("Buyer", lambda doc, data, item, n: data.get("buyer_name"), width=30),
    Column("Line", lambda doc, data, item, n: n, "number", 6),
    Column("Description", lambda doc, data, item, n: item.get("description"), width=40),
    Column("HSN/SAC", lambda doc, data, item, n: item.get("hsn"), width=10),
    Column("Qty", lambda doc, data, item, n: item.get("qty"), "number", 8),
    Column("Rate", lambda doc, data, item, n: item.get("rate"), "money", 12),
    Column("GST %", lambda doc, data, item, n: item.get("gst_rate"), "number", 7),
    Column("Amount", lambda doc, data, item, n: item.get("amount"), "money", 14),
    Column("Currency", lambda doc, data, item, n: data.get("currency"), width=9),
    Column("Document ID", lambda doc, data, item, n: str(doc.pk), width=38),
]

# L6: one row per tax line (e.g. VAT 20 % and VAT 5 % on one UK invoice, or GST + QST in Quebec).
TAX_COLUMNS = [
    Column("Number", lambda doc, data, tax, n: data.get("number"), width=20),
    Column("Date", lambda doc, data, tax, n: data.get("date"), "date", 12),
    Column("Seller", lambda doc, data, tax, n: data.get("seller_name"), width=30),
    Column("Buyer", lambda doc, data, tax, n: data.get("buyer_name"), width=30),
    Column("Country", lambda doc, data, tax, n: doc.country or None, width=8),
    Column("Line", lambda doc, data, tax, n: n, "number", 6),
    Column("Tax type", lambda doc, data, tax, n: tax.get("type"), width=9),
    Column("Tax name", lambda doc, data, tax, n: _tax_names().get(tax.get("type")), width=24),
    Column("As printed", lambda doc, data, tax, n: tax.get("label"), width=30),
    Column("Rate %", lambda doc, data, tax, n: tax.get("rate"), "number", 8),
    Column("On amount", lambda doc, data, tax, n: tax.get("base"), "money", 14),
    Column("Tax amount", lambda doc, data, tax, n: tax.get("amount"), "money", 14),
    Column(
        "Included in prices",
        lambda doc, data, tax, n: "Yes" if tax.get("included") else "No",
        width=10,
    ),
    Column("Currency", lambda doc, data, tax, n: data.get("currency"), width=9),
    Column("Document ID", lambda doc, data, tax, n: str(doc.pk), width=38),
]


def _tax_names() -> dict[str, str]:
    return {t.code: t.name for t in rule_files.get().taxes.types}


def _email_date(doc):
    email = doc.source_file.email_message
    return email.received_at.date().isoformat() if email and email.received_at else None


def documents_for_export(user, only_approved: bool = False, document_type: str | None = None):
    qs = (
        Document.objects.filter(user=user, extraction__isnull=False)
        .select_related("source_file__email_message", "extraction__duplicate_of__source_file")
        .order_by("created_at")
    )
    if only_approved:
        qs = qs.filter(status=DocumentStatus.APPROVED)
    if document_type:
        qs = qs.filter(document_type=document_type)
    return list(qs)


def document_rows(docs, columns=None):
    columns = columns or document_columns()
    for doc in docs:
        data = doc.extraction.data or {}
        yield [_typed(c, c.get(doc, data)) for c in columns]


def item_rows(docs):
    for doc in docs:
        data = doc.extraction.data or {}
        for n, item in enumerate(data.get("line_items") or [], start=1):
            yield [_typed(c, c.get(doc, data, item, n)) for c in ITEM_COLUMNS]


def tax_rows(docs):
    for doc in docs:
        data = doc.extraction.data or {}
        for n, tax in enumerate(_lines(data), start=1):
            yield [_typed(c, c.get(doc, data, tax, n)) for c in TAX_COLUMNS]


def _typed(column: Column, value):
    if value in (None, ""):
        return None
    if column.kind == "date":
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            return str(value)
    if column.kind in ("money", "number"):
        try:
            return float(value)
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def safe_text(value: str) -> str:
    """A cell must never start like a formula."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


# --- Excel -------------------------------------------------------------------------------


def build_xlsx(docs) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Documents"
    columns = document_columns()
    _sheet(ws, columns, document_rows(docs, columns))
    _sheet(wb.create_sheet("Line items"), ITEM_COLUMNS, item_rows(docs))
    _sheet(wb.create_sheet("Tax lines"), TAX_COLUMNS, tax_rows(docs))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _sheet(ws, columns, rows):
    header_fill = PatternFill("solid", fgColor="1F4E78")
    for ci, col in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=ci, value=col.title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(ci)].width = col.width
    r = 1
    for r, row in enumerate(rows, start=2):
        for ci, (col, value) in enumerate(zip(columns, row, strict=True), start=1):
            cell = ws.cell(row=r, column=ci)
            if isinstance(value, str):
                cell.value = value
                cell.data_type = "s"  # never a formula, even if it starts with "="
            else:
                cell.value = value
            if col.kind == "money":
                cell.number_format = MONEY
            elif col.kind == "date" and value is not None:
                cell.number_format = DATE
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{max(r, 1)}"


# --- CSV ---------------------------------------------------------------------------------


def build_csv(docs, table: str = "documents") -> bytes:
    if table == "items":
        columns, rows = ITEM_COLUMNS, item_rows(docs)
    elif table == "taxes":
        columns, rows = TAX_COLUMNS, tax_rows(docs)
    else:
        columns = document_columns()
        rows = document_rows(docs, columns)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([c.title for c in columns])
    for row in rows:
        writer.writerow([_csv_value(c, v) for c, v in zip(columns, row, strict=True)])
    return buf.getvalue().encode("utf-8-sig")  # the BOM makes Excel read ₹ and other symbols right


def _csv_value(column: Column, value):
    if value is None:
        return ""
    if isinstance(value, date):
        return value.strftime("%d-%m-%Y")
    if isinstance(value, float):
        if column.kind == "money":
            return f"{value:.2f}"
        return str(int(value)) if value == int(value) else f"{value:g}"
    if isinstance(value, int):
        return str(value)
    return safe_text(str(value))
