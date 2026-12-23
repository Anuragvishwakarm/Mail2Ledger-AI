"""
Country and language of a document (L3).

Country comes ONLY from evidence printed on the invoice: the seller's tax ID format, currency
codes and signs, the seller's address (country words, postal codes) and tax names. The language
is never used for the country: an English invoice can be from India, the UK or Canada, and a
German one from Germany, Austria or Switzerland. When the evidence is missing or disagrees, the
country is left empty ("Not sure") and the review screen asks the user to choose.

The language is detected offline (langdetect, already installed with OnnxTR) and is only a hint.
"""

from __future__ import annotations

import re

from . import rules as rule_files

# How much each kind of evidence counts.
WEIGHTS = {
    "seller tax ID": 0.6,
    "other tax ID": 0.2,
    "currency code": 0.3,
    "currency sign": 0.2,
    "address": 0.25,
    "postal code": 0.25,
    "tax name": 0.15,
}
MIN_SCORE = 0.3  # less than this in total: not sure
DISAGREE = 0.5  # the second country has at least half the score of the first: not sure
CURRENCY_COUNTRY = {"INR": "IN", "GBP": "GB", "CAD": "CA", "CHF": "CH"}  # EUR and USD: many countries
SIGN_COUNTRY = {"₹": "IN", "£": "GB"}
SUPPORTED_LANGUAGES = {"en", "de", "fr", "es", "it", "nl"}


def detect_country(lines: list[str], seller_end: int | None) -> dict:
    """
    lines: the document's lines in reading order. seller_end: index of the buyer block
    ("Bill To", "Rechnungsempfänger"), so the seller's part is the lines above it.
    -> {"country": "DE" or None, "confidence": 0-1, "reasons": [...], "unsure": text or None}
    """
    countries = rule_files.get().countries
    text = "\n".join(lines)
    end = seller_end if seller_end is not None else min(len(lines), 8)
    seller_part = "\n".join(lines[:end])
    evidence: list[tuple[str, str, str]] = []  # (kind, country, what was seen)

    seen_ids = set()
    for code, c in countries.items():
        for name, rx in c.tax_ids:
            for m in rx.finditer(text.upper()):
                value = re.sub(r"\s", "", m.group(0))
                if value in seen_ids:
                    continue
                seen_ids.add(value)
                before_buyer = seller_end is None or text[: m.start()].count("\n") < seller_end
                first_id = not any(k == "seller tax ID" for k, _, _ in evidence)
                kind = "seller tax ID" if before_buyer and first_id else "other tax ID"
                evidence.append((kind, code, f"{name} {value}"))
    for iso, code in CURRENCY_COUNTRY.items():
        if re.search(rf"\b{iso}\b", text):
            evidence.append(("currency code", code, iso))
    for sign, code in SIGN_COUNTRY.items():
        if sign in text:
            evidence.append(("currency sign", code, sign))
    for code, c in countries.items():
        for rx in c.address_words:
            m = rx.search(seller_part)
            if m:
                evidence.append(("address", code, m.group(0)))
                break
        if c.postal_code is not None:
            m = c.postal_code.search(seller_part)
            if m:
                evidence.append(("postal code", code, m.group(0)))
        for rx in c.tax_names:
            m = rx.search(text)
            if m:
                evidence.append(("tax name", code, m.group(0)))
                break

    scores: dict[str, float] = {}
    for kind, code, _ in evidence:
        scores[code] = scores.get(code, 0) + WEIGHTS[kind]
    reasons = [
        f"{kind}: {seen} ({countries[code].name if code in countries else code})" for kind, code, seen in evidence
    ]
    if not scores:
        return {"country": None, "confidence": 0.0, "reasons": [], "unsure": "no tax ID, currency or address found"}
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    best, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    confidence = round(min(0.99, best_score) * best_score / sum(scores.values()), 2)
    if best_score < MIN_SCORE:
        return {"country": None, "confidence": confidence, "reasons": reasons, "unsure": "too little evidence"}
    if second_score >= DISAGREE * best_score:
        names = " / ".join(countries[c].name for c, _ in ranked[:2] if c in countries)
        return {
            "country": None,
            "confidence": confidence,
            "reasons": reasons,
            "unsure": f"the signs disagree ({names})",
        }
    return {"country": best, "confidence": confidence, "reasons": reasons, "unsure": None}


def detect_language(text: str) -> str | None:
    """Language code (en, de, ...) as a hint, or None. Offline; numbers and IDs are ignored."""
    try:
        from langdetect import DetectorFactory, detect_langs
    except ImportError:
        return None
    DetectorFactory.seed = 0  # same answer every time
    words = [w for w in re.split(r"\s+", text) if w and not any(ch.isdigit() for ch in w)]
    clean = " ".join(words)
    if len(clean) < 20:
        return None
    try:
        ranked = detect_langs(clean)
    except Exception:  # noqa: BLE001  (langdetect raises its own error when it finds no letters)
        return None
    for guess in ranked:
        if guess.lang in SUPPORTED_LANGUAGES:
            return guess.lang
    return None
