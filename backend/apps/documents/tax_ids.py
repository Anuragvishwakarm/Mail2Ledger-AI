"""
Tax ID checks per country (L4). Plain Python, no extra packages, nothing sent anywhere.

Every check gives three separate answers:
    format    True/False: length, characters and fixed parts are right
    checksum  True/False/None: the check digit is right (None = format wrong, so not tried)
    official  always "not_checked": no government register is contacted (that would send the
              tax ID to an outside service; the app works offline)

Supported: India GSTIN, Germany USt-IdNr, Austria UID (ATU), Switzerland UID (CHE),
United Kingdom VAT, Canada Business Number (BN9 / BN15), France TVA.
The same rules as python-stdnum (checked against it in the tests of the evaluation folder).
"""

from __future__ import annotations

import re
from collections.abc import Callable

NOT_CHECKED = "not_checked"

# type -> (country, plain-English name)
TYPES = {
    "IN_GSTIN": ("IN", "GSTIN (India)"),
    "DE_VAT": ("DE", "USt-IdNr. (Germany VAT number)"),
    "AT_VAT": ("AT", "UID (Austria VAT number)"),
    "CH_UID": ("CH", "UID (Switzerland)"),
    "GB_VAT": ("GB", "VAT number (United Kingdom)"),
    "CA_BN": ("CA", "Business Number (Canada)"),
    "FR_VAT": ("FR", "TVA number (France)"),
}


def compact(value: str) -> str:
    return re.sub(r"[\s.\-/]", "", value or "").upper()


def _luhn_sum(digits: str) -> int:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10


# --- India: GSTIN -------------------------------------------------------------------------

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_FORMAT = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PAN_HOLDER_TYPES = set("ABCFGHJLPTK")  # 4th PAN letter: company, person, firm, trust ...


def gstin_check_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        value = GSTIN_CHARS.index(ch) * (2 if i % 2 else 1)
        total += value // 36 + value % 36
    return GSTIN_CHARS[(36 - total % 36) % 36]


def _in_gstin(v: str) -> tuple[bool, bool | None]:
    ok = (
        bool(GSTIN_FORMAT.match(v))
        and (1 <= int(v[:2]) <= 38 or v[:2] in ("96", "97", "99"))
        and v[5] in PAN_HOLDER_TYPES
        and v[7:11] != "0000"
    )
    return ok, (gstin_check_char(v[:14]) == v[14]) if ok else None


# --- Germany: DE + 9 digits, ISO 7064 Mod 11,10 -------------------------------------------


def _de_vat(v: str) -> tuple[bool, bool | None]:
    if not re.fullmatch(r"DE[1-9][0-9]{8}", v):
        return False, None
    product = 10
    for ch in v[2:10]:
        total = (int(ch) + product) % 10 or 10
        product = (2 * total) % 11
    check = 11 - product
    return True, (0 if check == 10 else check) == int(v[10])


# --- Austria: ATU + 8 digits ----------------------------------------------------------------


def _at_vat(v: str) -> tuple[bool, bool | None]:
    if not re.fullmatch(r"ATU[0-9]{8}", v):
        return False, None
    return True, (6 - _luhn_sum(v[3:10])) % 10 == int(v[10])


# --- Switzerland: CHE + 9 digits (VAT numbers add MWST / TVA / IVA) -------------------------


def _ch_uid(v: str) -> tuple[bool, bool | None]:
    v = re.sub(r"(MWST|TVA|IVA)$", "", v)
    if not re.fullmatch(r"CHE[0-9]{9}", v):
        return False, None
    s = sum(w * int(n) for w, n in zip((5, 4, 3, 2, 7, 6, 5, 4), v[3:11], strict=True))
    check = (11 - s) % 11
    return True, check != 10 and check == int(v[11])


# --- United Kingdom: GB + 9 or 12 digits (or GD / HA + 3) -----------------------------------

GB_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 1)


def _gb_vat(v: str) -> tuple[bool, bool | None]:
    if v[:1].isdigit():
        v = "GB" + v
    if not re.fullmatch(r"GB([0-9]{9}|[0-9]{12}|GD[0-4][0-9]{2}|HA[5-9][0-9]{2})", v):
        return False, None
    body = v[2:]
    if body.startswith(("GD", "HA")):
        return True, True  # government departments / health authorities have no check digits
    nine = body[:9]
    total = sum(w * int(d) for w, d in zip(GB_WEIGHTS, nine, strict=True)) % 97
    # Older numbers give 0; newer ones ("+55" scheme) give 42 (55 also accepted, like python-stdnum).
    return True, total == 0 or (total in (42, 55) and int(nine[:3]) >= 100)


# --- Canada: Business Number, 9 digits (+ program code such as RT0001) --------------------------


def _ca_bn(v: str) -> tuple[bool, bool | None]:
    if not re.fullmatch(r"[0-9]{9}((RC|RM|RP|RT|RZ|RR|RG|SL)[0-9]{4})?", v):
        return False, None
    return True, _luhn_sum(v[:9]) == 0


# --- France: FR + 2-digit key + SIREN -----------------------------------------------------------


def _fr_vat(v: str) -> tuple[bool, bool | None]:
    if not re.fullmatch(r"FR[0-9]{2}[0-9]{9}", v):
        return False, None
    siren = v[4:]
    key_ok = int(v[2:4]) == (12 + 3 * (int(siren) % 97)) % 97
    return True, key_ok and (siren.startswith("000") or _luhn_sum(siren) == 0)


CHECKS: dict[str, Callable[[str], tuple[bool, bool | None]]] = {
    "IN_GSTIN": _in_gstin,
    "DE_VAT": _de_vat,
    "AT_VAT": _at_vat,
    "CH_UID": _ch_uid,
    "GB_VAT": _gb_vat,
    "CA_BN": _ca_bn,
    "FR_VAT": _fr_vat,
}
# Which type a value looks like (first match), before the check digit is tried.
SHAPES = [
    ("IN_GSTIN", re.compile(r"^[0-9]{2}[A-Z0-9]{10}[A-Z0-9]Z[A-Z0-9]$")),
    ("DE_VAT", re.compile(r"^DE[0-9]{9}$")),
    ("AT_VAT", re.compile(r"^ATU[0-9]{8}$")),
    ("CH_UID", re.compile(r"^CHE[0-9]{9}(MWST|TVA|IVA)?$")),
    ("GB_VAT", re.compile(r"^GB[0-9A-Z]{5,12}$")),
    ("FR_VAT", re.compile(r"^FR[0-9A-Z]{2}[0-9]{9}$")),
    ("CA_BN", re.compile(r"^[0-9]{9}([A-Z]{2}[0-9]{4})?$")),
]


def identify(value: str, country: str | None = None) -> str | None:
    """The tax ID type of a value. A plain 9-digit number counts as Canadian only on a Canadian invoice."""
    v = compact(value)
    for id_type, shape in SHAPES:
        if shape.match(v):
            if id_type == "CA_BN" and not re.search(r"[A-Z]", v) and country not in ("CA", None):
                continue
            return id_type
    if country == "GB" and re.fullmatch(r"[0-9]{9}([0-9]{3})?", v):
        return "GB_VAT"
    return None


def check(value: str, country: str | None = None) -> dict:
    """-> {value, type, name, country, format, checksum, official}. type None = not a known format."""
    v = compact(value)
    id_type = identify(v, country)
    if id_type is None:
        return {
            "value": v,
            "type": None,
            "name": "Unknown tax ID format",
            "country": None,
            "format": False,
            "checksum": None,
            "official": NOT_CHECKED,
        }
    ok_format, checksum = CHECKS[id_type](v)
    return {
        "value": v,
        "type": id_type,
        "name": TYPES[id_type][1],
        "country": TYPES[id_type][0],
        "format": ok_format,
        "checksum": checksum,
        "official": NOT_CHECKED,
    }


def problem(label: str, status: dict) -> str | None:
    """A plain warning for the review screen, or None when format and check digit are right."""
    v = status["value"]
    if status["type"] is None:
        return f"{label} {v}: this is not a tax ID format we know. Please check it."
    if not status["format"]:
        return f"{label} {v} does not have the right format for a {status['name']}. Please check it."
    if not status["checksum"]:
        return f"{label} {v} does not look valid (check digit is wrong for a {status['name']}). Please check it."
    return None
