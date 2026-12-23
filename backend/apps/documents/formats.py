"""
Numbers, dates and currencies as printed in different countries (L3).

Only reading into a standard form happens here (1.234,56 -> 1234.56, 05.12.2026 -> 2026-12-05).
Nothing is translated, and the printed text is kept by the caller.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from . import rules as rule_files

DATE_LIKE = re.compile(r"\b\d{1,4}[./-]\d{1,2}[./-]\d{2,4}\b")
CURRENCY_WORDS = re.compile(r"\b(rs|inr|usd|eur|gbp|cad|chf)\b\.?", re.IGNORECASE)
CURRENCY_SIGNS = "₹€£$"
# One number as printed: 1,234.56 / 1.234,56 / 1 234,56 / 1'234.56 / (12.00) / -0.40
NUMBER_TOKEN = re.compile(r"\(?-?\d(?:[\d.,'  ]*\d)?\)?")
ISO_CURRENCIES = ("INR", "EUR", "GBP", "CAD", "USD", "CHF", "AUD")
SYMBOLS = {"€": "EUR", "£": "GBP", "₹": "INR"}


# --- Numbers --------------------------------------------------------------------------------------


def to_number(raw: str, dec: str = ".") -> float | None:
    """One printed number -> float. `dec` is the document's decimal mark ('.' or ',')."""
    s = raw.strip().replace("'", "").replace(" ", "").replace(" ", "").replace(" ", "")
    negative = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("()-")
    if not s:
        return None
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."  # the last mark is the decimal mark
    elif re.search(r"[.,]\d{1,2}$", s) and s.count(s[-3] if s[-3] in ".," else s[-2]) == 1:
        dec = s[-3] if s[-3] in ".," else s[-2]  # "234,88" or "12.5": a single mark before 1-2 digits
    thousands = "." if dec == "," else ","
    s = s.replace(thousands, "")
    if dec == ",":
        s = s.replace(",", ".")
    if s.count(".") > 1:
        return None
    try:
        value = Decimal(s).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None
    return float(-value if negative else value)


def is_ambiguous_number(raw: str) -> bool:
    """'1.234' or '1,234': a thousand or one-point-two-three-four? Only the document style tells."""
    s = raw.strip("()- ")
    return bool(re.fullmatch(r"\d{1,3}[.,]\d{3}", s))


def parse_amount(text, dec: str = ".") -> float | None:
    """'₹ 1,083.00', 'Rs. 1,083/-', '1.234,56 €', 'CGST @9% 463.50', '(12.00)' -> number. Takes the last number."""
    if text is None:
        return None
    if isinstance(text, int | float | Decimal):
        return float(text)
    s = str(text).replace("/-", " ")
    for sign in CURRENCY_SIGNS:
        s = s.replace(sign, " ")
    s = CURRENCY_WORDS.sub(" ", s)
    s = re.sub(r"@\s*\d+(?:[.,]\d+)?\s*%", " ", s)  # "CGST @9% 463.50": the rate is not the amount
    s = re.sub(r"\d+(?:[.,]\d+)?\s*%", " ", s)  # "19 %" is a rate, not an amount
    s = DATE_LIKE.sub(" ", s)
    found = [m.group(0) for m in NUMBER_TOKEN.finditer(s)]
    if not found:
        return None
    return to_number(found[-1], dec)


def decimal_evidence(text: str) -> tuple[int, int]:
    """How many amounts in the text look like 1,23 (comma) and like 1.23 (dot)."""
    t = DATE_LIKE.sub(" ", text)
    comma = len(re.findall(r"\d,\d{2}(?![\d.,])", t))
    dot = len(re.findall(r"\d\.\d{2}(?![\d.,])", t))
    return comma, dot


def choose_decimal(text: str, country_decimal: str | None) -> tuple[str, bool]:
    """
    -> (decimal mark, unsure). The document's own amounts decide first; then the country's
    rule; else '.', and `unsure` when the document has numbers like 1.234 that could be read two ways.
    """
    comma, dot = decimal_evidence(text)
    if comma != dot:
        return ("," if comma > dot else "."), False
    if country_decimal:
        return country_decimal, False
    unsure = any(is_ambiguous_number(m.group(0)) for m in NUMBER_TOKEN.finditer(DATE_LIKE.sub(" ", text)))
    return ".", unsure


# --- Dates ----------------------------------------------------------------------------------------


def _iso(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def _year(text: str) -> int:
    y = int(text)
    return y + 2000 if y < 100 else y


def _month(word: str) -> int | None:
    months = rule_files.get().months
    w = word.lower().strip(".")
    return months.get(w) or months.get(w[:4]) or months.get(w[:3])


def read_date(text, order: str = "DMY") -> tuple[str | None, bool]:
    """
    Printed date -> ('YYYY-MM-DD' or None, ambiguous). `order` is the country's rule: DMY, MDY or
    unclear. 03/04/2026 is ambiguous when the country's order is unclear; 13/04/2026 never is.
    """
    if not text:
        return None, False
    s = unicodedata.normalize("NFC", str(text)).strip().lower()
    m = re.search(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", s)
    if m:
        return _iso(int(m[1]), int(m[2]), int(m[3])), False
    m = re.search(r"\b(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{2,4})\b", s)
    if m:
        a, b, y = int(m[1]), int(m[2]), _year(m[3])
        if a > 12 and b <= 12:
            return _iso(y, b, a), False
        if b > 12 and a <= 12:
            return _iso(y, a, b), False
        if order == "MDY":
            return _iso(y, a, b), False
        return _iso(y, b, a), order == "unclear" and a != b
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\.?[-/. ,]*([a-zäöüé]{3,9})\.?[-/. ,]*(\d{2,4})\b", s)
    if m and _month(m[2]):
        return _iso(_year(m[3]), _month(m[2]), int(m[1])), False
    m = re.search(r"\b([a-zäöüé]{3,9})\.?[-/. ]*(\d{1,2})(?:st|nd|rd|th)?[, ]+(\d{4})\b", s)
    if m and _month(m[1]):
        return _iso(int(m[3]), _month(m[1]), int(m[2])), False
    return None, False


def parse_date(text, order: str = "DMY") -> str | None:
    return read_date(text, order)[0]


# --- Currency -------------------------------------------------------------------------------------


def find_currency(text: str, country: str | None) -> tuple[str | None, str | None]:
    """
    -> (ISO code or None, reason it is unsure or None). An ISO code on the invoice wins, then a
    sign that means one currency (€ £ ₹ Rs), then '$' with the country's rule. A '$' with no
    country is never guessed.
    """
    codes = [c for c in ISO_CURRENCIES if re.search(rf"\b{c}\b", text)]
    symbols = {code for sign, code in SYMBOLS.items() if sign in text}
    if re.search(r"\bRs\.?\s?\d", text):
        symbols.add("INR")
    if len(codes) == 1:
        return codes[0], None
    if len(codes) > 1:
        return None, f"several currencies on the invoice ({', '.join(codes)})"
    if len(symbols) == 1:
        return symbols.pop(), None
    if len(symbols) > 1:
        return None, "several currency signs on the invoice"
    known = rule_files.get().countries.get(country or "")
    if re.search(r"\$\s?\d|\d\s?\$", text):
        if known and known.dollar:
            return known.dollar, None
        return None, "'$' can be several currencies and the country is not sure"
    if known and known.currency:
        return known.currency, None  # no sign at all: the country's own currency
    return None, "no currency found on the invoice"
