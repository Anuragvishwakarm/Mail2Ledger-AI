"""
Transaction extraction (D5): our own rules, no paid APIs and no AI service.

Input:  the pages of one document as the layout step left them (lines, label/value
        fields, tables; see reading/layout.py).
Output: one flat dict of invoice / receipt values plus line items, and a list of
        checks ("Taxable value + taxes is not equal to the total") for the review screen.

Every value is a plain string, number or None so the same dict is stored in the
database, edited in the review form and written to Excel / CSV.
"""

import re
import unicodedata

from . import formats, tax_ids
from . import rules as rule_files
from .country import detect_country, detect_language
from .formats import is_ambiguous_number, read_date, to_number  # noqa: F401  (used by callers and tests)

EXTRACTION_VERSION = 3  # L4: tax lines, tax IDs of all supported countries

# What the review form edits, in this order. Amount fields hold numbers (or None).
TEXT_FIELDS = [
    "doc_type",
    "number",
    "date",
    "due_date",
    "seller_name",
    "seller_gstin",
    "seller_tax_id",
    "buyer_name",
    "buyer_gstin",
    "buyer_tax_id",
    "place_of_supply",
    "currency",
    "against_invoice",
    "payment_mode",
    "payment_reference",
]
AMOUNT_FIELDS = ["taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total"]
ITEM_FIELDS = ["description", "hsn", "qty", "rate", "gst_rate", "amount"]
ITEM_NUMBERS = {"qty", "rate", "gst_rate", "amount"}
# One tax line: type (code from rules/taxes.json), label as printed, rate %, amount it is on, tax amount,
# and whether it is already inside the other amounts ("inkl. MwSt.").
TAX_LINE_FIELDS = ["type", "label", "rate", "base", "amount", "included"]

DOC_TYPES = {
    "purchase_invoice": "Purchase invoice",
    "sales_invoice": "Sales invoice",
    "invoice": "Invoice",
    "payment_receipt": "Payment receipt",
    "other": "Other",
}

GSTIN_RE = re.compile(r"\b[0-9OIS]{2}[A-Z0-9]{5}[0-9OISBZ]{4}[A-Z0-9][A-Z0-9]Z[A-Z0-9]\b")
INDIAN_TAXES = ("cgst", "sgst", "igst", "cess")

# --- Small parsers (kept for the review form, Excel and older callers) -----------------------


def parse_amount(text, dec: str = ".") -> float | None:
    """'₹ 1,083.00', 'Rs. 1,083/-', '1.234,56 €' (dec=','), '(12.00)' -> number. Takes the last number."""
    return formats.parse_amount(text, dec)


def parse_percent(text) -> float | None:
    if text is None:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*%?", str(text))
    return float(m.group(1).replace(",", ".")) if m else None


def parse_date(text, order: str = "DMY") -> str | None:
    """Day first unless the country writes the month first. Returns 'YYYY-MM-DD' or None."""
    return formats.parse_date(text, order)


GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_checksum_ok(gstin: str) -> bool:
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", gstin or ""):
        return False
    total = 0
    for i, ch in enumerate(gstin[:14]):
        v = GSTIN_CHARS.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return GSTIN_CHARS[(36 - total % 36) % 36] == gstin[14]


TO_DIGIT = {"O": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2", "G": "6"}
TO_LETTER = {v: k for k, v in TO_DIGIT.items() if k not in ("L", "G")} | {"6": "G"}


def fix_gstin(raw: str) -> str:
    """Undo common OCR mix-ups (O/0, I/1, S/5, B/8) using the fixed GSTIN pattern."""
    g = raw.upper().replace(" ", "")
    if len(g) != 15 or gstin_checksum_ok(g):
        return g
    pattern = "DDLLLLLDDDDLXZX"  # D digit, L letter, X either
    chars = list(g)
    for i, kind in enumerate(pattern):
        if kind == "D" and not chars[i].isdigit():
            chars[i] = TO_DIGIT.get(chars[i], chars[i])
        elif kind == "L" and chars[i].isdigit():
            chars[i] = TO_LETTER.get(chars[i], chars[i])
        elif kind == "Z" and chars[i] == "2":
            chars[i] = "Z"
    return "".join(chars)


def norm_label(text: str) -> str:
    """'Rechnungs-Nr.:' -> 'rechnungsnr', 'Invoice No.' -> 'invoice no'. Letters of any language are kept."""
    text = unicodedata.normalize("NFC", text or "").lower().replace(":", " ")
    return re.sub(r"\s{2,}", " ", re.sub(r"[^\w%#/ ]+|_", "", text)).strip()


# --- Extraction --------------------------------------------------------------------------


def empty() -> dict:
    data = {k: None for k in TEXT_FIELDS + AMOUNT_FIELDS}
    data["tax_lines"] = []
    data["line_items"] = []
    return data


def extract(pages: list[dict]) -> dict:
    """pages: [{"page_number": 1, "layout": {...}, "text": "..."}] -> extracted values."""
    return extract_all(pages)[0]


class _Reader:
    """How this document writes numbers and dates (from its country, or from its own amounts)."""

    def __init__(self, dec: str, dec_unsure: bool, order: str):
        self.dec, self.dec_unsure, self.order = dec, dec_unsure, order
        self.uncertain: dict[str, str] = {}

    def amount(self, name: str, value: str) -> float | None:
        amount = formats.parse_amount(value, self.dec)
        if amount is not None and self.dec_unsure:
            tokens = formats.NUMBER_TOKEN.findall(formats.DATE_LIKE.sub(" ", value))
            if tokens and is_ambiguous_number(tokens[-1]):
                self.uncertain[name] = (
                    f"'{tokens[-1]}' can be read two ways (thousands or decimals) and the number style is not sure"
                )
        return amount

    def date(self, name: str, value: str) -> str | None:
        iso, ambiguous = read_date(value, self.order)
        if iso and ambiguous:
            self.uncertain[name] = f"'{value.strip()[:20]}' can be day/month or month/day; read as {iso}"
        return iso


def extract_all(pages: list[dict], country: str | None = None) -> tuple[dict, dict]:
    """
    -> (values, about). values: the flat dict the review form edits. about: language, country
    (with confidence and reasons), the original label and printed value of each field, and the
    values that are marked yellow because they can be read more than one way.
    `country`: a country the user chose; it replaces the detected one.
    """
    rules = rule_files.get()
    data = empty()
    lines: list[tuple[int, int, str]] = []  # (page index, line index, text)
    fields: list[tuple[int, dict]] = []
    tables: list[dict] = []
    for pi, page in enumerate(pages):
        layout = page.get("layout") or {}
        if layout.get("lines"):
            page_lines = [ln["text"] for ln in layout["lines"]]
        else:
            page_lines = [t for t in (page.get("text") or "").split("\n") if t.strip()]
        lines += [(pi, li, unicodedata.normalize("NFC", t)) for li, t in enumerate(page_lines)]
        fields += [(pi, f) for f in layout.get("fields", [])]
        tables += layout.get("tables", [])
    plain = [t for _, _, t in lines]
    full_text = "\n".join(plain)

    party_at, buyer_name = _buyer_block(pages, lines, rules)
    seller_end = next((n for n, (pi, li, _) in enumerate(lines) if (pi, li) >= party_at), None) if party_at else None
    place = detect_country(plain, seller_end)
    if country:
        place = {
            "country": country,
            "confidence": 1.0,
            "reasons": ["chosen by you"] + place["reasons"],
            "unsure": None,
        }
    rules_of = rules.countries.get(place["country"] or "")
    dec, dec_unsure = formats.choose_decimal(full_text, rules_of.decimal if rules_of else None)
    reader = _Reader(dec, dec_unsure, rules_of.date_order if rules_of else "unclear")
    originals: dict[str, dict] = {}

    totals: list[tuple[int, int, float, dict]] = []  # (rank, order, value, original)
    pairs = [
        (f.get("key") or "", f.get("label") or norm_label(f.get("key") or ""), f.get("value") or "") for _, f in fields
    ]
    _match_pairs(pairs, data, reader, originals, totals, rules)
    missing = [k for k in ("number", "date", "due_date", "taxable_value", "total") if data[k] is None]
    if missing:  # labels the layout step did not pair (OCR lines, other languages): try line by line
        found_before = set(originals)
        line_totals: list = []
        extra = empty()
        _match_pairs(_line_pairs(plain), extra, reader, originals, line_totals, rules)
        for k in missing:
            if k == "total":
                if not totals and line_totals:
                    totals = line_totals
            elif extra[k] is not None:
                data[k] = extra[k]
        for k in set(originals) - found_before:
            if k not in missing:
                originals.pop(k)
    if totals:
        best = max(totals, key=lambda t: (t[0], t[1]))
        data["total"] = best[2]
        originals["total"] = best[3]

    if buyer_name:
        data["buyer_name"] = buyer_name[:120]
    _gstins(data, lines, party_at)
    _tax_ids(data, lines, party_at, rules, place["country"])
    _seller_name(data, plain, rules)
    _doc_type(data, full_text, rules)
    data["currency"], currency_unsure = formats.find_currency(full_text, place["country"])
    data["line_items"] = _items(tables, reader, rules)
    data["tax_lines"] = _tax_lines(plain, reader, rules)
    sync_taxes(data, lines_win=False, originals=originals)
    _fill_gaps(data)

    uncertain = dict(reader.uncertain)
    if currency_unsure:
        uncertain["currency"] = f"Currency not sure: {currency_unsure}."
    if place["country"] is None:
        uncertain["country"] = f"Country not sure: {place['unsure']}. Please choose it."
    about = {
        "language": detect_language(full_text),
        "country": place["country"],
        "country_confidence": place["confidence"],
        "country_reasons": place["reasons"][:12],
        "decimal_mark": dec,
        "date_order": reader.order,
        "uncertain": uncertain,
        "originals": originals,
    }
    return data, about


def _match_pairs(pairs, data, reader: "_Reader", originals, totals, rules) -> None:
    """(printed label, normalised label, printed value) -> fields. The first matching rule wins."""
    for order, (key, label, value) in enumerate(pairs):
        value = value.strip()
        if not value or not label:
            continue
        for name, rule in rules.fields.items():
            if not rule.search(label):
                continue
            original = {"label": key.strip()[:80], "value": value.split("\n")[0].strip()[:120]}
            if name in AMOUNT_FIELDS:
                amount = reader.amount(name, value)
                if amount is None:
                    continue
                if name == "total":
                    rank = next((r for rx, r in rules.total_rank if rx.search(label)), 1)
                    totals.append((rank, order, amount, original))
                elif data[name] is None:
                    data[name] = amount
                    originals[name] = original
            elif name in ("date", "due_date"):
                if data[name] is None:
                    data[name] = reader.date(name, value)
                    if data[name]:
                        originals[name] = original
            elif data[name] is None:
                if name == "number" and not re.search(r"\d", value.split("\n")[0]):
                    continue  # "Rechnung" / "Invoice" as a title, not a number
                data[name] = value.split("\n")[0].strip()[:120]
                originals[name] = original
            break


LINE_PAIR = re.compile(r"^\s*(?P<label>[^\d:]{2,45}?)\s*(?::|\s{2,}|\s(?=[-(]?[€£$₹]?\s?\d))\s*(?P<value>\S.*)$")


def _line_pairs(lines: list[str]) -> list[tuple[str, str, str]]:
    """'Rechnungsnummer: RE-2026-0412' / 'Nettobetrag  1.657,00 €' -> (label, normalised label, value)."""
    out = []
    for line in lines:
        m = LINE_PAIR.match(line)
        if m and re.search(r"\w", m["label"]):
            out.append((m["label"], norm_label(m["label"]), m["value"]))
    return out


def _buyer_block(pages, lines, rules):
    """The 'Bill To' / 'Rechnungsempfänger' block: where it starts and the buyer's name."""
    for pi, page in enumerate(pages):
        for f in (page.get("layout") or {}).get("fields", []):
            if rules.buyer_label.search(norm_label(f.get("key", "") or "")):
                return (pi, f.get("row", 0)), (f.get("value") or "").split("\n")[0].strip() or None
    for n, (pi, li, text) in enumerate(lines):
        m = rules.buyer_label.search(norm_label(text.split(":")[0]))
        if m and (":" in text or len(text.split()) <= 3):
            rest = text.split(":", 1)[1].strip(" -") if ":" in text else ""
            if not rest and n + 1 < len(lines):
                rest = lines[n + 1][2].strip()
            return (pi, li), rest or None
    return None, None


def _gstins(data, lines, party_at) -> None:
    before, after = [], []
    for pi, li, text in lines:
        for m in GSTIN_RE.finditer(text.upper()):
            g = fix_gstin(m.group(0))
            if party_at is not None and (pi, li) >= party_at:
                after.append(g)
            else:
                before.append(g)
    if before:
        data["seller_gstin"] = before[0]
    if after:
        data["buyer_gstin"] = after[0]
    elif len(before) > 1:  # no "Bill To" found: first GSTIN seller, second buyer
        data["buyer_gstin"] = before[1]


def _tax_ids(data, lines, party_at, rules, country) -> None:
    """Tax IDs of every supported country. Seller = before the 'Bill To' block, buyer = after it."""
    patterns = [rx for c in rules.countries.values() for _, rx in c.tax_ids]
    before, after = [], []
    for pi, li, text in lines:
        found = [fix_gstin(m.group(0)) for m in GSTIN_RE.finditer(text.upper())]
        for rx in patterns:
            found += [tax_ids.compact(m.group(0)) for m in rx.finditer(text.upper())]
        for value in found:
            side = after if party_at is not None and (pi, li) >= party_at else before
            if value not in before + after:
                side.append(value)
    if before:
        data["seller_tax_id"] = before[0]
    if after:
        data["buyer_tax_id"] = after[0]
    elif len(before) > 1:  # no "Bill To" found: first one seller, second one buyer
        data["buyer_tax_id"] = before[1]


TABLE_ROW = re.compile(r"^\s*\d{1,3}[.)]?\s+\S")  # a numbered row of the items table, not a total


def _tax_lines(lines: list[str], reader: "_Reader", rules) -> list[dict]:
    """'zzgl. MwSt. 19 % auf 161,50 €  30,69 €', 'GST 5%  17.17', 'CGST @ 9%  463.50' -> tax lines."""
    taxes = rules.taxes
    out: list[dict] = []
    for line in lines:
        m = taxes.line.match(line)
        if not m or TABLE_ROW.match(line):
            continue
        tail = line[m.end() :]
        if taxes.not_amount.search(tail[:16]):
            continue  # "GST No: ...", "USt-IdNr.: DE..." are numbers of the tax office
        rate_m = re.search(r"(\d{1,2}(?:[.,]\d{1,3})?)\s*%", line)
        base_m = taxes.base.search(line)
        rest = line[m.end() :]
        rest = re.sub(r"\d{1,2}(?:[.,]\d{1,3})?\s*%", " ", rest)
        if base_m:
            rest = rest.replace(base_m.group(0).split(None, 1)[-1], " ", 1)
        if re.search(r"[A-Za-zÀ-ÿ]{3,}", re.sub(r"\b(?:Rs|INR|EUR|GBP|CAD|USD|CHF|auf|on|of|sur)\b", "", rest)):
            continue  # more words after the tax name: a sentence or a header, not a tax line
        amount = formats.parse_amount(rest, reader.dec) if re.search(r"\d", rest) else None
        if amount is None:
            continue
        name = m["name"].lower()
        tax_type = next((t.code for t in taxes.types if t.words and t.words.match(name)), "OTHER")
        item = {
            "type": tax_type,
            "label": line.strip()[:120],
            "rate": float(rate_m.group(1).replace(",", ".")) if rate_m else None,
            "base": formats.parse_amount(base_m["base"], reader.dec) if base_m else None,
            "amount": amount,
            "included": bool(taxes.included.match(line)),
        }
        if not any((t["type"], t["rate"], t["amount"]) == (item["type"], item["rate"], amount) for t in out):
            out.append(item)
    return out


def sync_taxes(data: dict, lines_win: bool, originals: dict | None = None) -> None:
    """
    Keep the tax lines and the old Indian columns (CGST, SGST, IGST, Cess) in step.
    lines_win=True (the user edited the tax lines): the columns are the sums of the lines.
    lines_win=False (read by the rules): a column found by its label but missing from the lines
    is added as a line; a column that is empty gets the sum of its lines.
    """
    taxes = rule_files.get().taxes
    lines = data.get("tax_lines") or []
    field_of = {t.code: t.indian_field for t in taxes.types if t.indian_field}
    code_of = {}
    for t in taxes.types:
        if t.indian_field and t.indian_field not in code_of:
            code_of[t.indian_field] = t.code
    for field_name in INDIAN_TAXES:
        mine = [t for t in lines if field_of.get(t.get("type")) == field_name and t.get("amount") is not None]
        if lines_win:
            data[field_name] = round(sum(t["amount"] for t in mine), 2) if mine else None
        elif data.get(field_name) is not None and not mine:
            label = ((originals or {}).get(field_name) or {}).get("label") or code_of[field_name]
            rate = parse_percent(label) if "%" in label else None
            lines.append(
                {
                    "type": code_of[field_name],
                    "label": label,
                    "rate": rate,
                    "base": None,
                    "amount": data[field_name],
                    "included": False,
                }  # fmt: skip
            )
        elif data.get(field_name) is None and mine:
            data[field_name] = round(sum(t["amount"] for t in mine), 2)
    data["tax_lines"] = lines


def _seller_name(data, lines, rules) -> None:
    """Seller = the first line at the top that is not the document title."""
    for text in lines[:4]:
        name = rules.title_words.sub(" ", text)
        name = re.sub(r"\s{2,}", " ", name).strip(" -:|")
        letters = sum(ch.isalpha() for ch in name)
        if letters >= 3 and not GSTIN_RE.search(name.upper()) and ":" not in name:
            data["seller_name"] = name[:120]
            return


def _doc_type(data, text, rules) -> None:
    head = text[:500]
    receipt = rules.receipt_words.search(head)
    invoice = rules.invoice_words.search(head)
    if receipt and (not invoice or receipt.start() < invoice.start()):
        data["doc_type"] = "payment_receipt"
    elif invoice or data["total"] is not None:
        data["doc_type"] = "invoice"
    else:
        data["doc_type"] = "other"


def _columns(labels: list[str], rules) -> dict[str, int]:
    """Header labels -> which column holds what. The line total is the last 'amount'-like column."""
    columns: dict[str, int] = {}
    for name, rule in rules.columns.items():
        matches = [ci for ci, lb in enumerate(labels) if rule.search(lb or "") and ci not in columns.values()]
        if matches:
            columns[name] = matches[-1] if name == "amount" else matches[0]
    return columns


def _letters(rows: list[list[str]], ci: int) -> int:
    return sum(sum(ch.isalpha() for ch in (r[ci] if ci < len(r) else "")) for r in rows)


def _items(tables: list[dict], reader: "_Reader", rules) -> list[dict]:
    items = []
    for table in tables:
        labels = table.get("header_labels") or []
        columns = _columns(labels, rules)
        if "description" not in columns or "amount" not in columns:
            continue
        # "Item | Description": both labels look like a description column. Take the one with the most
        # words in it (item codes such as P-101 have few letters).
        taken = {ci for k, ci in columns.items() if k != "description"}
        options = [
            ci for ci, lb in enumerate(labels) if rules.columns["description"].search(lb or "") and ci not in taken
        ]
        if len(options) > 1:
            columns["description"] = max(options, key=lambda ci: (_letters(table.get("rows", []), ci), -ci))
        for row in table.get("rows", []):
            cell = {k: (row[ci] if ci < len(row) else "") for k, ci in columns.items()}
            item = {
                "description": _without_row_number(cell.get("description"), len(items) + 1),
                "hsn": (cell.get("hsn") or "").strip()[:20] or None,
                "qty": formats.parse_amount(cell.get("qty"), reader.dec),
                "rate": formats.parse_amount(cell.get("rate"), reader.dec),
                "gst_rate": parse_percent(cell.get("gst_rate")) if cell.get("gst_rate") else None,
                "amount": formats.parse_amount(cell.get("amount"), reader.dec),
            }
            if item["description"] and item["amount"] is not None:
                items.append(item)
    return items


def _without_row_number(text, row_number: int) -> str | None:
    """'1 Visiting cards printing' -> 'Visiting cards printing' when '1' is this row's number (OCR joins
    the No. column to the description). Other numbers ('500 pcs', '2 x ...') are kept."""
    text = (text or "").strip()
    m = re.match(r"^(\d{1,3})[.)]?\s+(?=\S)", text)
    if m and int(m.group(1)) == row_number and re.match(r"[^\d\W]", text[m.end() :]):
        text = text[m.end() :]
    return text[:300] or None


def _fill_gaps(data: dict) -> None:
    """Work out values that are clearly implied by the others."""
    items_sum = round(sum(i["amount"] or 0 for i in data["line_items"]), 2)
    taxes = sum(t["amount"] or 0 for t in data.get("tax_lines") or [] if not t.get("included"))
    if data["taxable_value"] is None and data["line_items"]:
        data["taxable_value"] = items_sum
    if data["total"] is None and data["taxable_value"] is not None and taxes:
        data["total"] = round(data["taxable_value"] + taxes + (data["round_off"] or 0), 2)


# --- Direction and checks ---------------------------------------------------------------


def classify(data: dict, my_gstins: set[str]) -> str:
    """invoice -> purchase_invoice / sales_invoice when we know which GSTIN is the user's company."""
    doc_type = data.get("doc_type") or "other"
    if doc_type != "invoice" or not my_gstins:
        return doc_type
    if data.get("buyer_gstin") in my_gstins:
        return "purchase_invoice"
    if data.get("seller_gstin") in my_gstins:
        return "sales_invoice"
    return doc_type


def tax_id_status(data: dict, country: str | None = None) -> dict:
    """{"seller": {...}, "buyer": {...}}: format / check digit / official (never checked) per tax ID."""
    out = {}
    for side in ("seller", "buyer"):
        value = data.get(f"{side}_tax_id") or data.get(f"{side}_gstin")
        if value:
            out[side] = tax_ids.check(value, country)
    return out


def checks(data: dict, country: str | None = None) -> list[str]:
    """
    Plain-language warnings shown on the review screen and in the Excel file.
    The GST rules (CGST = SGST, IGST alone) are for Indian invoices; the sum check for every country.
    """
    out = []
    is_receipt = data.get("doc_type") == "payment_receipt"
    if not data.get("number"):
        out.append("Receipt number not found." if is_receipt else "Invoice number not found.")
    if not data.get("date"):
        out.append("Date not found.")
    if data.get("total") is None:
        out.append("Amount received not found." if is_receipt else "Total amount not found.")
    for side, status in tax_id_status(data, country).items():
        name = "GSTIN" if status["type"] == "IN_GSTIN" else "tax ID"
        message = tax_ids.problem(f"{side.capitalize()} {name}", status)
        if message:
            out.append(message)
    if is_receipt:
        return out
    cgst, sgst, igst = (data.get(k) or 0 for k in ("cgst", "sgst", "igst"))
    if abs(cgst - sgst) > 0.01:
        out.append("CGST and SGST should be equal.")
    if igst and (cgst or sgst):
        out.append("An invoice has either IGST or CGST + SGST, not both.")
    taxable, total = data.get("taxable_value"), data.get("total")
    lines = [t for t in data.get("tax_lines") or [] if t.get("amount") is not None]
    indian = country == "IN" or any(data.get(k) for k in INDIAN_TAXES) or bool(data.get("seller_gstin"))
    if taxable is not None and total is not None and indian:
        expected = taxable + cgst + sgst + igst + (data.get("cess") or 0) + (data.get("round_off") or 0)
        if abs(expected - total) > 1.0:
            out.append(f"Taxable value + taxes = {expected:,.2f}, but the total is {total:,.2f}.")
    elif taxable is not None and total is not None and lines:
        # Net + all taxes = total. "inkl. MwSt." lines are inside the total, so a gross amount
        # without them is also right.
        all_taxes = sum(t["amount"] for t in lines)
        added = sum(t["amount"] for t in lines if not t.get("included"))
        round_off = data.get("round_off") or 0
        if all(abs(taxable + taxes + round_off - total) > 0.05 for taxes in {all_taxes, added}):
            expected = round(taxable + all_taxes + round_off, 2)
            out.append(f"Net amount + taxes = {expected:,.2f}, but the total is {total:,.2f}.")
    for t in lines:
        if t.get("rate") is not None and t.get("base") is not None:
            should = round(t["base"] * t["rate"] / 100, 2)
            if abs(should - t["amount"]) > 0.05:
                out.append(
                    f"{t.get('type')} {t['rate']:g}%: {t['rate']:g}% of {t['base']:,.2f} is {should:,.2f}, "
                    f"but the tax line says {t['amount']:,.2f}."
                )
    items = data.get("line_items") or []
    gross_items = any(t.get("included") for t in lines)  # prices include the tax: items add up to the total
    if items and taxable is not None:
        items_sum = sum(i.get("amount") or 0 for i in items)
        if abs(items_sum - taxable) > 1.0 and not (gross_items and total is not None and abs(items_sum - total) <= 1.0):
            out.append(f"Line items add up to {items_sum:,.2f}, but the taxable value is {taxable:,.2f}.")
    return out


def clean(data: dict) -> dict:
    """Make user-edited values safe and typed (strings trimmed, amounts numbers)."""
    out = empty()
    for k in TEXT_FIELDS:
        v = data.get(k)
        out[k] = str(v).strip()[:200] if v not in (None, "") else None
    if out["doc_type"] not in DOC_TYPES:
        out["doc_type"] = "other"
    for k in ("date", "due_date"):
        if out[k]:
            out[k] = parse_date(out[k])
    for side in ("seller", "buyer"):
        # One tax ID per party. The GSTIN column is filled when it is an Indian GSTIN.
        value = out[f"{side}_tax_id"] or out[f"{side}_gstin"]
        value = tax_ids.compact(value) if value else None
        out[f"{side}_tax_id"] = value
        out[f"{side}_gstin"] = value if value and tax_ids.identify(value) == "IN_GSTIN" else None
    for k in AMOUNT_FIELDS:
        out[k] = parse_amount(data.get(k)) if data.get(k) not in (None, "") else None
    if isinstance(data.get("tax_lines"), list):
        codes = {t.code for t in rule_files.get().taxes.types}
        for line in data["tax_lines"][:50]:
            row = {
                "type": str(line.get("type") or "OTHER").upper(),
                "label": str(line.get("label") or "").strip()[:120] or None,
                "included": bool(line.get("included")),
            }
            if row["type"] not in codes:
                row["type"] = "OTHER"
            for k in ("rate", "base", "amount"):
                v = line.get(k)
                row[k] = parse_amount(v) if v not in (None, "") else None
            if row["amount"] is not None or row["rate"] is not None:
                out["tax_lines"].append({k: row[k] for k in TAX_LINE_FIELDS})
        sync_taxes(out, lines_win=True)
    else:  # older callers send only the CGST / SGST / IGST / Cess columns
        sync_taxes(out, lines_win=False)
    for item in (data.get("line_items") or [])[:500]:
        row = {}
        for k in ITEM_FIELDS:
            v = item.get(k)
            if k in ITEM_NUMBERS:
                row[k] = parse_amount(v) if v not in (None, "") else None
            else:
                row[k] = str(v).strip()[:300] if v not in (None, "") else None
        if any(v is not None for v in row.values()):
            out["line_items"].append(row)
    return out


# --- How sure the OCR was ------------------------------------------------------------------

CHECK_BELOW = 0.85  # values read with less OCR confidence than this are marked "please check"


def _inside(box, word_box) -> bool:
    cx, cy = (word_box[0] + word_box[2]) / 2, (word_box[1] + word_box[3]) / 2
    return box[0] - 0.002 <= cx <= box[2] + 0.002 and box[1] - 0.002 <= cy <= box[3] + 0.002


def _matches(key: str, value, text: str, dec: str = ".") -> bool:
    if not text:
        return False
    if key in AMOUNT_FIELDS:
        return parse_amount(text, dec) == value
    if key in ("date", "due_date"):
        return parse_date(text) == value or parse_date(text, "MDY") == value
    return str(value).upper() in text.upper().replace(" ", "") or str(value).upper() in text.upper()


def confidence(pages: list[dict], data: dict, dec: str = ".") -> dict[str, float]:
    """
    For values read by OCR: the lowest word confidence (0-1) of the words they came from.
    Empty for text PDFs and email text, where every letter is exact.
    """
    if not any(w.get("c", 1) < 0.999 for p in pages for w in p.get("words") or []):
        return {}
    out: dict[str, float] = {}
    keys = [k for k in TEXT_FIELDS + AMOUNT_FIELDS if k not in ("doc_type", "currency")]
    for key in keys:
        value = data.get(key)
        if value in (None, ""):
            continue
        found = None
        for page in pages:
            words = page.get("words") or []
            layout = page.get("layout") or {}
            for f in layout.get("fields", []):
                box = f.get("value_box")
                if box and _matches(key, value, f.get("value", ""), dec):
                    cs = [w.get("c", 1) for w in words if _inside(box, w["b"])]
                    if cs:
                        found = min(cs)
                        break
            if found is None:
                for line in layout.get("lines", []):
                    if _matches(key, value, line.get("text", ""), dec) and line.get("words"):
                        cs = [words[i].get("c", 1) for i in line["words"] if i < len(words)]
                        if cs:
                            found = min(cs)
                            break
            if found is not None:
                break
        if found is not None:
            out[key] = round(float(found), 3)
    return out
