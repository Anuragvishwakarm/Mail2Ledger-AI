"""
Optional offline translation (L5): German item descriptions -> an EXTRA English text.

- The original text is never changed or replaced. Invoice numbers, tax IDs, company names, dates,
  currencies and amounts are never translated (only item descriptions are sent to the model).
- Runs on this PC with the Argos Translate German-English model (MIT / CC0) on CTranslate2 (MIT)
  and SentencePiece (Apache-2.0). Nothing is sent to any service.
- If it is switched off (TRANSLATION_ENABLED=False), not installed or the model is not downloaded,
  the app works exactly as before and shows the original text only.
- Machine translation can be wrong. When the numbers in the English text differ from the original
  (e.g. "m²" -> "m2"), the review screen says so; the original is what counts.
"""

from __future__ import annotations

import logging
import re
import threading
from pathlib import Path

from django.conf import settings

log = logging.getLogger(__name__)

ENGINE = "Argos Translate German-English (offline)"
LANGUAGES = {"de": "de_en"}  # document language -> model folder
_lock = threading.Lock()
_loaded: dict[str, tuple] = {}


def model_dir(language: str = "de") -> Path:
    return Path(settings.TRANSLATION_MODEL_DIR) / LANGUAGES[language]


def status(language: str = "de") -> dict:
    """{"available": bool, "reason": plain text when not available}."""
    if not settings.TRANSLATION_ENABLED:
        return {"available": False, "reason": "Translation is switched off (TRANSLATION_ENABLED=False in .env)."}
    if language not in LANGUAGES:
        return {"available": False, "reason": "No translation model for this language."}
    try:
        import ctranslate2  # noqa: F401
        import sentencepiece  # noqa: F401
    except ImportError:
        return {
            "available": False,
            "reason": "Translation is not installed. Run: pip install -r requirements\\translation.txt",
        }
    folder = model_dir(language)
    if not (folder / "model" / "model.bin").exists() or not (folder / "sentencepiece.model").exists():
        return {
            "available": False,
            "reason": "The translation model is not downloaded. Run: python manage.py download_translation_model",
        }
    return {"available": True, "reason": ""}


def _model(language: str):
    with _lock:
        if language not in _loaded:
            import ctranslate2
            import sentencepiece

            folder = model_dir(language)
            translator = ctranslate2.Translator(str(folder / "model"), device="cpu", compute_type="int8")
            pieces = sentencepiece.SentencePieceProcessor(model_file=str(folder / "sentencepiece.model"))
            _loaded[language] = (translator, pieces)
        return _loaded[language]


def translate(texts, language: str) -> dict[str, str]:
    """Original text -> English. Empty when translation is not available. Texts without letters are skipped."""
    wanted = sorted({t.strip() for t in texts if t and re.search(r"[^\W\d_]{2}", t)})
    if not wanted or not status(language)["available"]:
        return {}
    try:
        translator, pieces = _model(language)
        results = translator.translate_batch(
            [pieces.encode(t, out_type=str) for t in wanted], beam_size=4, max_decoding_length=256
        )
        return {src: pieces.decode(r.hypotheses[0]).strip() for src, r in zip(wanted, results, strict=True)}
    except Exception as exc:  # never break reading an invoice because of the optional translation
        log.warning("Translation failed (%s); the original text is shown.", type(exc).__name__)
        return {}


def numbers_differ(original: str, english: str) -> bool:
    return re.findall(r"\d+", original or "") != re.findall(r"\d+", english or "")
