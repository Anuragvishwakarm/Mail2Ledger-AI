"""
Offline language detection test for L2. NOT used by the app.

Two detectors are compared:
    langdetect  already installed (OnnxTR needs it), Apache-2.0, nothing new to download
    lingua      lingua-language-detector, Apache-2.0, about 290 MB installed; tested only if installed

The language is only a hint shown to the user. It is never used to decide the country.
Only the languages we plan to support are allowed, so a short text cannot come back as,
for example, Afrikaans.
"""

from __future__ import annotations

import re

SUPPORTED = ("en", "de", "fr", "es", "it", "nl")
_lingua = None


def _clean(text: str) -> str:
    """Drop numbers, amounts, IDs and SAMPLE marks: they say nothing about the language."""
    text = re.sub(r"\S*\d\S*", " ", text or "")
    text = re.sub(r"\b(SAMPLE|MUSTER|EXEMPLE)\b", " ", text, flags=re.IGNORECASE)
    return " ".join(text.split())


def with_langdetect(text: str) -> str | None:
    try:
        from langdetect import DetectorFactory, detect_langs
    except ImportError:
        return None
    DetectorFactory.seed = 0  # same answer every run
    text = _clean(text)
    if len(text) < 20:
        return None
    try:
        ranked = detect_langs(text)
    except Exception:  # noqa: BLE001  (langdetect raises its own error type when it finds no letters)
        return None
    for guess in ranked:
        if guess.lang in SUPPORTED:
            return guess.lang
    return None


def with_lingua(text: str) -> str | None:
    global _lingua
    try:
        from lingua import IsoCode639_1, Language, LanguageDetectorBuilder
    except ImportError:
        return None
    if _lingua is None:
        languages = [
            Language.from_iso_code_639_1(getattr(IsoCode639_1, code.upper()))
            for code in SUPPORTED
        ]
        _lingua = LanguageDetectorBuilder.from_languages(*languages).build()
    text = _clean(text)
    if len(text) < 20:
        return None
    found = _lingua.detect_language_of(text)
    return found.iso_code_639_1.name.lower() if found else None


def detect_all(text: str) -> dict[str, str | None]:
    return {"langdetect": with_langdetect(text), "lingua": with_lingua(text)}


# Short invoice texts (headers and footers), where detectors make most mistakes.
SHORT_TEXTS = [
    (
        "en",
        "Invoice date due date description quantity unit price total amount payment terms thank you",
    ),
    ("en", "Bill To Description Qty Unit Price Subtotal Total"),
    ("en", "Payment terms 30 days. Thank you for your business."),
    (
        "en",
        "Invoice Number Date of issue Payment due Invoice to Item Description Quantity Price Net total Amount due",
    ),
    (
        "en",
        "Tax Invoice Bill To Place of Supply Taxable Value Grand Total Amount in words",
    ),
    ("de", "Rechnung Rechnungsdatum Beschreibung Menge Einzelpreis Gesamtbetrag"),
    ("de", "Zahlbar innerhalb von 14 Tagen ohne Abzug."),
    ("de", "Kunde Bezeichnung Anzahl Preis Summe netto Rechnungsbetrag"),
    ("de", "Pos Beschreibung Menge MwSt Betrag Nettobetrag zzgl MwSt Gesamtbetrag"),
    ("fr", "Facture Date de facture Désignation Quantité Prix unitaire Total TTC"),
    ("fr", "Conditions de paiement 30 jours. Pas d'escompte pour paiement anticipé."),
]


def short_text_check() -> dict[str, list | None]:
    """-> {detector: [correct, total, [wrong (expected, got)]]}, None if not installed."""
    out: dict[str, list | None] = {}
    for name, fn in (("langdetect", with_langdetect), ("lingua", with_lingua)):
        got = [(lang, fn(text)) for lang, text in SHORT_TEXTS]
        if all(g is None for _, g in got):
            out[name] = None
            continue
        wrong = [(e, g) for e, g in got if e != g]
        out[name] = [len(got) - len(wrong), len(got), wrong]
    return out
