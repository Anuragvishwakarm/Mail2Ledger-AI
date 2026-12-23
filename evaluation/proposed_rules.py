"""
PROPOSED extraction rules (L1 experiment). NOT used by the app.

This file tests, inside the evaluation folder only, the fixes that the L1 investigation
found for German, UK and Canadian invoices. It reads the same layout lines the app makes
(text + line order) and returns values in a country-neutral shape:

    number, date, due_date, seller_name, buyer_name, seller_tax_id, buyer_tax_id,
    subtotal, total, currency, country, tax_lines [{type, name, rate, base, amount}],
    line_items [{amount, text}], evidence {...}, warnings [...]

Rules that matter (from the multilingual plan):
- Original text is kept. Nothing is translated; values are copied as printed and then
  turned into ISO dates / numbers.
- Country comes from tax IDs, currency codes and addresses. Never from the language alone.
- A "$" alone does not decide the currency. If nothing else tells, currency stays empty
  and a warning is added.
- Number format (1.234,56 or 1,234.56) is decided per document from its own amounts.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import taxid_checks

# --- Labels (original wording, several languages) -----------------------------------------

B = r"(?<![\wÄÖÜäöüß])"  # word start (also for words that start with an umlaut)

NUMBER_LABELS = [
    rf"{B}invoice\s*(?:no\.?|number|num\.?|#)",
    rf"{B}inv\.?\s*no\.?",
    rf"{B}bill\s*no\.?",
    rf"{B}receipt\s*(?:no\.?|number)",
    rf"{B}rechnungs?[\s-]*(?:nummer|nr\.?)",
    rf"{B}beleg(?:nummer|[\s-]*nr\.?)",
    rf"{B}facture\s*n[°o]\.?",
    rf"{B}n[°o]\s*de\s*facture",
    rf"{B}num[ée]ro\s*de\s*facture",
]
DATE_LABELS = [
    rf"{B}invoice\s*date",
    rf"{B}bill\s*date",
    rf"{B}receipt\s*date",
    rf"{B}rechnungsdatum",
    rf"{B}date\s*de\s*(?:la\s*)?facture",
    rf"{B}(?<!due )date",
    rf"{B}datum",
]
DUE_LABELS = [
    rf"{B}due\s*date",
    rf"{B}payment\s*due",
    rf"{B}due",
    rf"{B}f[äa]lligkeitsdatum",
    rf"{B}f[äa]llig\s*am",
    rf"{B}zahlbar\s*bis",
    rf"{B}date\s*d.?[ée]ch[ée]ance",
]
SUBTOTAL_LABELS = [
    r"^sub[\s-]*total",
    r"^taxable\s*(?:value|amount)",
    r"^total\s*\(?net\)?(?!\w)",
    r"^net\s*(?:total|amount)$",
    r"^nettobetrag",
    r"^zwischensumme",
    r"^summe\s*netto",
    r"^netto(?:summe)?",
    r"^total\s*ht",
    r"^montant\s*ht",
]
# (pattern, rank): the highest rank wins when several lines give a total
TOTAL_LABELS = [
    (r"^grand\s*total", 5),
    (r"^amount\s*(?:received|paid)", 5),
    (r"^gesamtbetrag", 5),
    (r"^rechnungsbetrag", 5),
    (r"^bruttobetrag", 4),
    (r"^endbetrag", 5),
    (r"^gesamtsumme", 4),
    (r"^total\s*ttc", 5),
    (r"^montant\s*ttc", 5),
    (r"^(?:invoice\s*total|total\s*invoice\s*(?:value|amount))", 4),
    (r"^(?:amount|balance)\s*(?:due|payable)", 3),
    (r"^total\s*(?:amount|payable|due)", 3),
    (r"^total(?:\s*\(?[A-Z]{3}\)?)?(?=\s|$|:)", 2),
]
BUYER_LABELS = [
    r"^bill(?:ed)?\s*to",  # each label must be followed by ':' or the end of the line (see below)
    r"^invoice\s*to",
    r"^sold\s*to",
    r"^customer",
    r"^buyer",
    r"^received\s*from",
    r"^rechnungsempf[äa]nger",
    r"^rechnungsadresse",
    r"^empf[äa]nger",
    r"^kunde",
    r"^factur[ée]\s*[àa]",
    r"^client",
]
TITLE_WORDS = (
    r"(tax\s+invoice|vat\s+invoice|proforma\s+invoice|invoice|bill\s+of\s+supply|payment\s+receipt|receipt|"
    r"credit\s+note|rechnung|gutschrift|quittung|facture|avoir)"
)
TITLE_AT_END = re.compile(rf"\s+{TITLE_WORDS}\s*$", re.IGNORECASE)

# tax names as printed -> tax type (configurable)
TAX_TYPES = {
    "cgst": "CGST",
    "sgst": "SGST",
    "utgst": "UTGST",
    "igst": "IGST",
    "cess": "CESS",
    "vat": "VAT",
    "mwst": "VAT",
    "ust": "VAT",
    "tva": "VAT",
    "gst": "GST",
    "tps": "GST",
    "hst": "HST",
    "tvh": "HST",
    "pst": "PST",
    "qst": "QST",
    "tvq": "QST",
}
TAX_LINE = re.compile(
    r"^(?:zzgl\.?|plus|add|inkl\.?|incl\.?|enthaltene)?\s*"
    r"(?P<name>cgst|sgst|utgst|igst|cess|vat|mwst|ust|tva|gst|tps|hst|tvh|pst|qst|tvq)\b\.?",
    re.IGNORECASE,
)
NOT_TAX_AMOUNT = re.compile(r"\b(no|nr|reg|number|id|registration)\b", re.IGNORECASE)

ISO_CURRENCIES = ("INR", "EUR", "GBP", "CAD", "USD", "CHF", "AUD")
SYMBOLS = {"€": "EUR", "£": "GBP", "₹": "INR"}

MONTHS = {
    **{
        m: i + 1
        for i, m in enumerate(
            [
                "jan",
                "feb",
                "mar",
                "apr",
                "may",
                "jun",
                "jul",
                "aug",
                "sep",
                "oct",
                "nov",
                "dec",
            ]
        )
    },
    "sept": 9,
    "mär": 3,
    "mrz": 3,
    "mai": 5,
    "okt": 10,
    "dez": 12,
    "janv": 1,
    "févr": 2,
    "fevr": 2,
    "mars": 3,
    "avr": 4,
    "juin": 6,
    "juil": 7,
    "août": 8,
    "aout": 8,
    "déc": 12,
}

TAX_ID_PATTERNS = [
    ("IN_GSTIN", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b")),
    ("DE_VAT", re.compile(r"\bDE\s?\d{3}\s?\d{3}\s?\d{3}(?!\d)")),
    ("GB_VAT", re.compile(r"\bGB\s?\d{3}\s?\d{4}\s?\d{2}(?:\s?\d{3})?(?!\d)")),
    ("CA_BN", re.compile(r"\b\d{9}\s?(?:RT|RC|RP|RM)\s?\d{4}\b")),
    ("FR_VAT", re.compile(r"\bFR\s?[0-9A-Z]{2}\s?\d{9}(?!\d)")),
]
COUNTRY_OF_ID = {
    "IN_GSTIN": "IN",
    "DE_VAT": "DE",
    "GB_VAT": "GB",
    "CA_BN": "CA",
    "FR_VAT": "FR",
}
COUNTRY_OF_CURRENCY = {
    "INR": "IN",
    "GBP": "GB",
    "CAD": "CA",
}  # EUR / USD: many countries
COUNTRY_WORDS = {
    "DE": r"\b(deutschland|germany)\b",
    "GB": r"\b(united\s+kingdom|england|scotland|wales)\b",
    "CA": r"\b(canada)\b|\b(BC|ON|QC|AB|MB|SK|NS|NB)\s+[A-Z]\d[A-Z]\s?\d[A-Z]\d\b",
    "IN": r"\b(india|maharashtra|karnataka)\b",
    "FR": r"\b(france)\b",
}

# --- Numbers and dates ----------------------------------------------------------------------

AMOUNT_TOKEN = re.compile(
    r"(?<![\w.,])-?\(?(?:\d{1,3}(?:[.,'\u202f ]\d{3})+|\d+)(?:[.,]\d{1,2})?\)?(?![\w]|[.,]\d|\s*%)"
)
DATE_LIKE = re.compile(r"\b\d{1,4}[./-]\d{1,2}[./-]\d{2,4}\b")


def decimal_style(text: str) -> str:
    """',' if the document writes 1.234,56, else '.'. Decided from the document's own amounts."""
    t = DATE_LIKE.sub(" ", text)
    comma = len(re.findall(r"\d,\d{2}(?![\d.,])", t))
    dot = len(re.findall(r"\d\.\d{2}(?![\d.,])", t))
    return "," if comma > dot else "."


def to_number(raw: str, dec: str) -> float | None:
    s = raw.strip().replace("'", "").replace(" ", "")
    negative = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("()-")
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
    thousands = "." if dec == "," else ","
    s = s.replace(thousands, "")
    if dec == ",":
        s = s.replace(",", ".")
    if s.count(".") > 1:
        return None
    try:
        value = round(float(s), 2)
    except ValueError:
        return None
    return -value if negative else value


def amounts_in(line: str, dec: str) -> list[float]:
    clean = DATE_LIKE.sub(" ", line)
    clean = re.sub(r"[€£$₹]|\b(?:Rs|INR|EUR|GBP|CAD|USD)\b\.?", " ", clean)
    out = []
    for m in AMOUNT_TOKEN.finditer(clean):
        v = to_number(m.group(0), dec)
        if v is not None:
            out.append(v)
    return out


def last_amount(line: str, dec: str) -> float | None:
    found = amounts_in(line, dec)
    return found[-1] if found else None


def _iso(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def parse_date(text: str, month_first: bool = False) -> str | None:
    s = unicodedata.normalize("NFC", text or "").strip().lower()
    m = re.match(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", s)
    if m:
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})\b", s)
    if m:
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        y = y + 2000 if y < 100 else y
        if a > 12 or (not month_first and b <= 12):
            return _iso(y, b, a)
        return _iso(y, a, b)
    m = re.match(
        r"(\d{1,2})\.?\s+([a-zäéû]{3,9})\.?\s+(\d{4})", s
    )  # 5. Dez. 2026 / 5 déc. 2026
    month = (MONTHS.get(m[2][:4]) or MONTHS.get(m[2][:3])) if m else None
    if month:
        return _iso(int(m[3]), month, int(m[1]))
    m = re.match(r"([a-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", s)  # Dec 5, 2026
    if m and m[1][:3] in MONTHS:
        return _iso(int(m[3]), MONTHS[m[1][:3]], int(m[2]))
    return None


# --- Helpers --------------------------------------------------------------------------------


def _value_after(line: str, pattern: str) -> str | None:
    m = re.search(pattern, line, re.IGNORECASE)
    if not m:
        return None
    rest = line[m.end() :]
    rest = re.sub(r"^[\s.:#]*", "", rest)
    return rest or None


def _compact(value: str) -> str:
    return re.sub(r"[\s.\-]", "", value).upper()


def _find_label_value(
    lines: list[str], patterns: list[str], parse
) -> tuple[object, str] | tuple[None, None]:
    for pattern in patterns:
        for line in lines:
            rest = _value_after(line, pattern + r"(?=[\s.:#]|$)")
            if rest is None:
                continue
            value = parse(rest)
            if value:
                return value, line
    return None, None


def _doc_number(rest: str) -> str | None:
    token = rest.split()[0] if rest.split() else ""
    token = token.strip(",;")
    if (
        re.search(r"\d", token)
        and len(token) >= 3
        and not re.fullmatch(r"[\d.,]+", token)
    ):
        return token
    if re.fullmatch(r"\d{3,}", token):
        return token
    return None


# --- Main -----------------------------------------------------------------------------------


def lines_of(pages: list[dict]) -> list[str]:
    out = []
    for page in pages:
        layout = page.get("layout") or {}
        if layout.get("lines"):
            out += [ln["text"] for ln in layout["lines"]]
        else:
            out += [t for t in (page.get("text") or "").split("\n")]
    return [unicodedata.normalize("NFC", ln).strip() for ln in out if ln and ln.strip()]


def extract(pages: list[dict]) -> dict:
    lines = lines_of(pages)
    text = "\n".join(lines)
    dec = decimal_style(text)
    data: dict = {
        "number": None,
        "date": None,
        "due_date": None,
        "seller_name": None,
        "buyer_name": None,
        "seller_tax_id": None,
        "buyer_tax_id": None,
        "subtotal": None,
        "total": None,
        "currency": None,
        "country": None,
        "tax_lines": [],
        "line_items": [],
        "evidence": {"decimal_separator": dec},
        "warnings": [],
    }

    # Buyer block
    buyer_at = None
    for i, line in enumerate(lines):
        if any(re.search(p + r"\s*(?::|$)", line, re.IGNORECASE) for p in BUYER_LABELS):
            buyer_at = i
            rest = re.sub(r"^[^:]*:\s*", "", line) if ":" in line else ""
            name = rest or (lines[i + 1] if i + 1 < len(lines) else "")
            data["buyer_name"] = name[:120] or None
            break

    # Seller name: first line without the document title
    for line in lines[:3]:
        name = TITLE_AT_END.sub("", line).strip(" -:|")
        if len(re.sub(r"[^A-Za-zÀ-ÿ]", "", name)) >= 3 and ":" not in name:
            data["seller_name"] = name[:120]
            break

    # Tax IDs (seller = before the buyer block, buyer = after it)
    found_ids: list[tuple[int, str, str]] = []
    for i, line in enumerate(lines):
        for id_type, rx in TAX_ID_PATTERNS:
            for m in rx.finditer(line.upper()):
                found_ids.append((i, id_type, _compact(m.group(0))))
    for i, id_type, value in found_ids:
        side = (
            "buyer_tax_id" if buyer_at is not None and i > buyer_at else "seller_tax_id"
        )
        if data[side] is None:
            data[side] = {
                "value": value,
                "type": id_type,
                **taxid_checks.check(id_type, value),
            }

    # Country: tax ID, then currency code, then address words. Never the language alone.
    evidence = []
    if data["seller_tax_id"]:
        evidence.append(("seller tax ID", COUNTRY_OF_ID[data["seller_tax_id"]["type"]]))
    for code in ISO_CURRENCIES:
        if re.search(rf"\b{code}\b", text) and code in COUNTRY_OF_CURRENCY:
            evidence.append((f"currency code {code}", COUNTRY_OF_CURRENCY[code]))
    seller_block = "\n".join(lines[: buyer_at if buyer_at is not None else 4])
    for country, rx in COUNTRY_WORDS.items():
        if re.search(rx, seller_block, re.IGNORECASE):
            evidence.append(("seller address", country))
    if evidence:
        data["country"] = evidence[0][1]
        data["evidence"]["country"] = [f"{why}: {c}" for why, c in evidence]
        if len({c for _, c in evidence}) > 1:
            data["warnings"].append(
                "Country signals disagree: "
                + ", ".join(f"{w}={c}" for w, c in evidence)
            )

    # Currency: ISO code first, then a symbol that means one currency, then "$" with the country
    codes = [c for c in ISO_CURRENCIES if re.search(rf"\b{c}\b", text)]
    symbols = {SYMBOLS[s] for s in SYMBOLS if s in text}
    if re.search(r"\bRs\.?\s?\d", text):
        symbols.add("INR")
    if len(codes) == 1:
        data["currency"] = codes[0]
    elif len(symbols) == 1:
        data["currency"] = symbols.pop()
    elif "$" in text:
        dollar = {"CA": "CAD", "US": "USD", "AU": "AUD"}.get(data["country"] or "")
        if dollar:
            data["currency"] = dollar
        else:
            data["warnings"].append(
                "'$' found but the country is unknown: currency not decided"
            )
    data["evidence"]["currency"] = {"codes": codes, "symbols": sorted(symbols)}

    month_first = data["country"] == "US"
    data["number"], _ = _find_label_value(lines, NUMBER_LABELS, _doc_number)
    data["due_date"], due_line = _find_label_value(
        lines, DUE_LABELS, lambda r: parse_date(r, month_first)
    )
    data["date"], _ = _find_label_value(
        [ln for ln in lines if ln != due_line],
        DATE_LABELS,
        lambda r: parse_date(r, month_first),
    )

    # Totals area and tax lines (a line that starts with a label and ends with an amount)
    totals: list[tuple[int, int, float]] = []
    for i, line in enumerate(lines):
        low = line.lower()
        amount = last_amount(line, dec)
        if amount is None or re.match(
            r"^\d+\s", line
        ):  # table rows start with a position number
            continue
        if data["subtotal"] is None and any(re.search(p, low) for p in SUBTOTAL_LABELS):
            data["subtotal"] = amount
            continue
        rank = next(
            (r for p, r in TOTAL_LABELS if re.search(p, line, re.IGNORECASE)), None
        )
        if rank and not re.match(r"^sub", low):
            totals.append((rank, i, amount))
            continue
        m = TAX_LINE.match(line)
        tail = line[m.end() :] if m else ""
        only_amount = m and not re.search(
            r"[A-Za-zÀ-ÿ]{2,}", re.sub(r"\b(?:Rs|INR|EUR|GBP|CAD)\b", "", tail)
        )
        if m and ("%" in line or only_amount) and not NOT_TAX_AMOUNT.search(tail[:12]):
            rate_m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", line)
            base_m = re.search(r"\b(?:auf|on|of|sur)\s+([\d.,]+)", line, re.IGNORECASE)
            data["tax_lines"].append(
                {
                    "type": TAX_TYPES[m["name"].lower()],
                    "name": m["name"],
                    "rate": float(rate_m[1].replace(",", ".")) if rate_m else None,
                    "base": to_number(base_m[1], dec) if base_m else None,
                    "amount": amount,
                    "original": line,
                }
            )
    if totals:
        data["total"] = max(totals)[2]

    # Line items: rows under a header that has 3+ known column words
    header_words = re.compile(
        r"\b(description|qty|quantity|unit\s*price|price|rate|amount|hsn|beschreibung|menge|einzelpreis|"
        r"betrag|pos|gesamtpreis|désignation|qté|prix|montant|réf)\b",
        re.IGNORECASE,
    )
    for i, line in enumerate(lines):
        if len(header_words.findall(line)) >= 3:
            for row in lines[i + 1 :]:
                low = row.lower()
                if any(re.search(p, low) for p in SUBTOTAL_LABELS) or any(
                    re.search(p, row, re.IGNORECASE) for p, _ in TOTAL_LABELS
                ):
                    break
                nums = amounts_in(row, dec)
                if len(nums) >= 2 and re.search(r"[A-Za-zÀ-ÿ]{3}", row):
                    data["line_items"].append({"amount": nums[-1], "text": row})
            break

    # Consistency checks (shown as warnings; nothing is approved automatically)
    tax_sum = round(sum(t["amount"] for t in data["tax_lines"]), 2)
    has_all = (
        data["subtotal"] is not None and data["total"] is not None and data["tax_lines"]
    )
    if has_all and abs(data["subtotal"] + tax_sum - data["total"]) > 0.02:
        data["warnings"].append("Subtotal + taxes does not equal the total")
    for side in ("seller_tax_id", "buyer_tax_id"):
        tid = data[side]
        if tid and not (tid["format"] and tid["checksum"]):
            data["warnings"].append(
                f"{side}: {tid['type']} fails the {'checksum' if tid['format'] else 'format'} check"
            )
    return data
