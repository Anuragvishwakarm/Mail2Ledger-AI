"""
Editable rule files for reading invoices in several languages and countries (L3).

- languages/<code>.json: label words of one language (English, German). The language of a
  document is only a hint: the labels of ALL language files are always tried, so a German
  label on an English invoice is still found.
- countries/<code>.json: number and date style, currency, and the evidence that tells the
  country (tax ID formats, address words, postal codes, tax names). The language is never
  evidence for the country.

The files are read once per process. A broken file stops with a clear message instead of
silently reading invoices wrong.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent

# Fields matched against "Label: value" pairs, in this order (the first match wins).
FIELD_ORDER = [
    "against_invoice",
    "due_date",
    "number",
    "date",
    "place_of_supply",
    "payment_mode",
    "payment_reference",
    "taxable_value",
    "cgst",
    "sgst",
    "igst",
    "cess",
    "round_off",
    "total",
]
COLUMNS = ["description", "hsn", "qty", "rate", "gst_rate", "amount"]
DATE_ORDERS = {"DMY", "MDY", "unclear"}


class RulesError(Exception):
    pass


@dataclass
class Language:
    code: str
    name: str


@dataclass
class Country:
    code: str
    name: str
    decimal: str
    date_order: str
    currency: str
    dollar: str | None
    tax_ids: list[tuple[str, re.Pattern]]
    address_words: list[re.Pattern]
    postal_code: re.Pattern | None
    tax_names: list[re.Pattern]


@dataclass
class TaxType:
    code: str
    name: str
    words: re.Pattern | None
    indian_field: str | None


@dataclass
class Taxes:
    """rules/taxes.json: the tax types and how a tax line is printed (L4)."""

    types: list[TaxType]
    line: re.Pattern  # start of a tax line: (before word) (rate %) <tax name>
    included: re.Pattern
    not_amount: re.Pattern
    base: re.Pattern

    def by_code(self, code: str) -> TaxType | None:
        return next((t for t in self.types if t.code == code), None)


@dataclass
class Rules:
    languages: list[Language]
    fields: dict[str, re.Pattern]  # field -> one pattern made of all languages' patterns
    total_rank: list[tuple[re.Pattern, int]]
    buyer_label: re.Pattern
    title_words: re.Pattern
    receipt_words: re.Pattern
    invoice_words: re.Pattern
    columns: dict[str, re.Pattern]
    header_words: set[str]
    months: dict[str, int]
    countries: dict[str, Country] = field(default_factory=dict)
    taxes: Taxes | None = None


def _compile(patterns: list[str], where: str, flags=re.IGNORECASE) -> re.Pattern:
    try:
        return re.compile("|".join(f"(?:{p})" for p in patterns), flags)
    except re.error as exc:
        raise RulesError(f"{where}: a pattern is not valid ({exc}).") from exc


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RulesError(f"Rule file {path.name} could not be read: {exc}") from exc


def load(directory: Path = RULES_DIR) -> Rules:
    langs = [_read(p) for p in sorted((directory / "languages").glob("*.json"))]
    if not langs:
        raise RulesError("No language files found in rules/languages.")
    collect: dict[str, list[str]] = {}
    for key in ("buyer_labels", "title_words", "receipt_words", "invoice_words"):
        collect[key] = [p for lang in langs for p in lang.get(key, [])]
    fields = {}
    for name in FIELD_ORDER:
        patterns = [p for lang in langs for p in lang.get("fields", {}).get(name, [])]
        if patterns:
            fields[name] = _compile(patterns, f"field {name}")
    unknown = {f for lang in langs for f in lang.get("fields", {})} - set(FIELD_ORDER)
    if unknown:
        raise RulesError(f"Unknown field name(s) in a language file: {', '.join(sorted(unknown))}")
    columns = {}
    for name in COLUMNS:
        patterns = [p for lang in langs for p in lang.get("columns", {}).get(name, [])]
        if patterns:
            columns[name] = _compile(patterns, f"column {name}")
    total_rank = []
    for lang in langs:
        for pattern, rank in lang.get("total_rank", []):
            total_rank.append((_compile([pattern], "total_rank"), int(rank)))
    total_rank.sort(key=lambda pr: -pr[1])
    months: dict[str, int] = {}
    for lang in langs:
        months.update({k.lower(): int(v) for k, v in lang.get("months", {}).items()})

    countries = {}
    for path in sorted((directory / "countries").glob("*.json")):
        c = _read(path)
        where = f"country file {path.name}"
        if c.get("decimal") not in (".", ","):
            raise RulesError(f"{where}: decimal must be '.' or ','.")
        if c.get("date_order") not in DATE_ORDERS:
            raise RulesError(f"{where}: date_order must be DMY, MDY or unclear.")
        countries[c["code"]] = Country(
            code=c["code"],
            name=c.get("name", c["code"]),
            decimal=c["decimal"],
            date_order=c["date_order"],
            currency=c.get("currency") or "",
            dollar=c.get("dollar"),
            tax_ids=[(n, _compile([p], where, 0)) for n, p in c.get("tax_ids", [])],
            address_words=[_compile([p], where) for p in c.get("address_words", [])],
            postal_code=_compile([c["postal_code"]], where, 0) if c.get("postal_code") else None,
            tax_names=[_compile([p], where) for p in c.get("tax_names", [])],
        )
    return Rules(
        taxes=load_taxes(directory / "taxes.json"),
        languages=[Language(lang["language"], lang.get("name", lang["language"])) for lang in langs],
        fields=fields,
        total_rank=total_rank,
        buyer_label=_compile([rf"^({p})\b" for p in collect["buyer_labels"]], "buyer_labels"),
        title_words=_compile([rf"\b({p})\b" for p in collect["title_words"]], "title_words"),
        receipt_words=_compile([rf"\b({p})\b" for p in collect["receipt_words"]], "receipt_words"),
        invoice_words=_compile([rf"\b({p})\b" for p in collect["invoice_words"]], "invoice_words"),
        columns=columns,
        header_words={w.lower() for lang in langs for w in lang.get("header_words", [])},
        months=months,
        countries=countries,
    )


INDIAN_FIELDS = {"cgst", "sgst", "igst", "cess"}


def load_taxes(path: Path) -> Taxes:
    t = _read(path)
    where = "taxes.json"
    types, names = [], []
    for item in t.get("types", []):
        code = str(item.get("code") or "").upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,11}", code):
            raise RulesError(f"{where}: tax code {code!r} must be 1-12 capital letters or digits.")
        if item.get("indian_field") not in (None, *INDIAN_FIELDS):
            raise RulesError(f"{where}: indian_field of {code} must be one of {', '.join(sorted(INDIAN_FIELDS))}.")
        words = item.get("words") or []
        types.append(
            TaxType(
                code=code,
                name=item.get("name") or code,
                words=_compile([rf"^(?:{w})$" for w in words], f"{where} {code}") if words else None,
                indian_field=item.get("indian_field"),
            )
        )
        names += words
    if not any(tt.code == "OTHER" for tt in types):
        types.append(TaxType("OTHER", "Other tax", None, None))
    if len({tt.code for tt in types}) != len(types):
        raise RulesError(f"{where}: a tax code is listed twice.")
    before = "|".join(f"(?:{w})" for w in t.get("before_words", [])) or "(?!)"
    line = _compile(
        [
            rf"^\s*(?:(?:{before})\.?\s+)?(?:(?P<rate1>\d{{1,2}}(?:[.,]\d{{1,3}})?)\s*%\s*)?"
            rf"(?P<name>{'|'.join(f'(?:{w})' for w in names)})(?![\wÄÖÜäöüß])\.?"
        ],
        f"{where} words",
    )
    return Taxes(
        types=types,
        line=line,
        included=_compile([rf"^\s*(?:{w})\b" for w in t.get("included_words", [])] or ["(?!)"], where),
        not_amount=_compile(
            [rf"(?<![A-Za-z])(?:{w})(?![A-Za-z])" for w in t.get("not_amount_words", [])] or ["(?!)"], where
        ),
        base=_compile(
            [rf"\b(?:{'|'.join(t.get('base_words', [])) or '(?!)'})\s+[€£$₹]?\s?(?P<base>\d[\d.,' ]*\d|\d)"], where
        ),
    )


@cache
def get() -> Rules:
    return load()
