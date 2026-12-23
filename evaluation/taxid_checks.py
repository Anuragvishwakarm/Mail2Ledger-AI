"""
Tax ID checks used by the L1 evaluation (reference code for TAX_ID_VALIDATION.md).

Each check returns a dict with three separate answers:
    format    - True/False: length, characters and fixed parts are right
    checksum  - True/False/None: the check digit is right (None = the format was wrong,
                so the checksum was not tried)
    official  - always "not_checked": no government register is contacted. That would
                send the tax ID to an outside service, which is not allowed without approval.

This file is NOT used by the app yet. It is plain Python with no extra packages.
"""

from __future__ import annotations

import re

NOT_CHECKED = "not_checked"

# --- India: GSTIN ------------------------------------------------------------------------

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_FORMAT = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
# 4th PAN letter = holder type (C company, P person, H HUF, F firm, A AOP, T trust,
# B BOI, L local authority, J artificial juridical person, G government, K Krish).
PAN_HOLDER_TYPES = set("ABCFGHJLPTK")


def gstin_check_char(first14: str) -> str:
    """Luhn mod 36 over the first 14 characters (factor 1,2,1,2,... from the left)."""
    total = 0
    for i, ch in enumerate(first14):
        value = GSTIN_CHARS.index(ch) * (2 if i % 2 else 1)
        total += value // 36 + value % 36
    return GSTIN_CHARS[(36 - total % 36) % 36]


def check_gstin(value: str) -> dict:
    v = re.sub(r"\s", "", value or "").upper()
    ok_format = (
        bool(GSTIN_FORMAT.match(v))
        and (
            1 <= int(v[:2]) <= 38 or v[:2] in ("96", "97", "99")
        )  # state / UT / special code
        and v[5] in PAN_HOLDER_TYPES
        and v[7:11] != "0000"
    )
    return {
        "type": "IN_GSTIN",
        "format": ok_format,
        "checksum": (gstin_check_char(v[:14]) == v[14]) if ok_format else None,
        "official": NOT_CHECKED,
    }


# --- Germany: USt-IdNr. ------------------------------------------------------------------

DE_FORMAT = re.compile(r"^DE[1-9][0-9]{8}$")


def de_check_digit(first8: str) -> int:
    """ISO 7064 Mod 11,10 over the first 8 digits."""
    product = 10
    for ch in first8:
        total = (int(ch) + product) % 10
        if total == 0:
            total = 10
        product = (2 * total) % 11
    check = 11 - product
    return 0 if check == 10 else check


def check_de_vat(value: str) -> dict:
    v = re.sub(r"[\s.\-]", "", value or "").upper()
    ok_format = bool(DE_FORMAT.match(v))
    digits = v[2:]
    return {
        "type": "DE_VAT",
        "format": ok_format,
        "checksum": (de_check_digit(digits[:8]) == int(digits[8]))
        if ok_format
        else None,
        "official": NOT_CHECKED,
    }


# --- United Kingdom: VAT registration number ---------------------------------------------

GB_FORMAT = re.compile(r"^GB([0-9]{9}|[0-9]{12}|GD[0-4][0-9]{2}|HA[5-9][0-9]{2})$")
GB_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 1)


def check_gb_vat(value: str) -> dict:
    v = re.sub(r"[\s.\-]", "", value or "").upper()
    if v and not v.startswith("GB") and v[:1].isdigit():
        v = "GB" + v
    ok_format = bool(GB_FORMAT.match(v))
    checksum = None
    if ok_format:
        body = v[2:]
        if body.startswith(("GD", "HA")):
            checksum = (
                True  # government departments / health authorities have no check digits
            )
        else:
            nine = body[:9]
            total = sum(w * int(d) for w, d in zip(GB_WEIGHTS, nine, strict=True)) % 97
            # Weighted sum mod 97. Older numbers give 0; numbers issued from about 2010 use the
            # "+55" scheme and give 42. 55 is also accepted (same rule as python-stdnum).
            # Numbers starting below 100 may only give 0.
            checksum = total == 0 or (total in (42, 55) and int(nine[:3]) >= 100)
    return {
        "type": "GB_VAT",
        "format": ok_format,
        "checksum": checksum,
        "official": NOT_CHECKED,
    }


# --- Canada: Business Number (BN9 / BN15) ------------------------------------------------

CA_FORMAT = re.compile(r"^[0-9]{9}((RC|RM|RP|RT|RZ|RR|RG|SL)[0-9]{4})?$")


def luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def check_ca_bn(value: str) -> dict:
    v = re.sub(r"[\s\-]", "", value or "").upper()
    ok_format = bool(CA_FORMAT.match(v))
    return {
        "type": "CA_BN",
        "format": ok_format,
        "checksum": luhn_ok(v[:9]) if ok_format else None,
        "official": NOT_CHECKED,
    }


# --- France: numéro de TVA (OCR test only) -----------------------------------------------

FR_FORMAT = re.compile(r"^FR[0-9]{2}[0-9]{9}$")


def check_fr_vat(value: str) -> dict:
    v = re.sub(r"[\s.\-]", "", value or "").upper()
    ok_format = bool(FR_FORMAT.match(v))
    checksum = None
    if ok_format:
        siren = v[4:]
        # Key = (12 + 3 x (SIREN mod 97)) mod 97, and the SIREN itself has a Luhn check digit
        # (except Monaco numbers, which start with 000). Newer letter keys are not handled here.
        key_ok = int(v[2:4]) == (12 + 3 * (int(siren) % 97)) % 97
        checksum = key_ok and (siren.startswith("000") or luhn_ok(siren))
    return {
        "type": "FR_VAT",
        "format": ok_format,
        "checksum": checksum,
        "official": NOT_CHECKED,
    }


# --- Austria: UID (ATU + 8 digits), added in L4 ------------------------------------------------


def check_at_vat(value: str) -> dict:
    v = re.sub(r"[\s.\-]", "", value or "").upper()
    ok_format = bool(re.match(r"^ATU[0-9]{8}$", v))
    checksum = None
    if ok_format:
        total = 0
        for i, ch in enumerate(reversed(v[3:10])):
            d = int(ch)
            if (
                i % 2
            ):  # Luhn over the 7 digits: every second digit from the right is doubled
                d = d * 2 - 9 if d > 4 else d * 2
            total += d
        checksum = (6 - total % 10) % 10 == int(v[10])
    return {
        "type": "AT_VAT",
        "format": ok_format,
        "checksum": checksum,
        "official": NOT_CHECKED,
    }


CHECKS = {
    "AT_VAT": check_at_vat,
    "IN_GSTIN": check_gstin,
    "DE_VAT": check_de_vat,
    "GB_VAT": check_gb_vat,
    "CA_BN": check_ca_bn,
    "FR_VAT": check_fr_vat,
}


def check(id_type: str, value: str) -> dict:
    return CHECKS[id_type](value)
