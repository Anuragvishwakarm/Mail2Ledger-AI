"""
OCR engines for the L2 side-by-side test. NOT used by the app.

    current       the app's engine today (OnnxTR fast_base + parseq, "french" character set)
    multilingual  the same text finder (fast_base) + the multilingual PARSeq text reader
                  (Felix92/onnxtr-parseq-multilingual-v1, Apache-2.0, ~97 MB, 195 characters
                  including ä ö ü ß)
    combined      the current engine reads every word; the multilingual reader reads the same
                  word again, and its result is used ONLY when it is the same word with accents
                  added (Burobedarf -> Bürobedarf, StraBe -> Straße). All other words keep the
                  current engine's text, so English and numbers are never made worse.

Both are built with the app's own OnnxTrEngine class, unchanged. The evaluation puts the
chosen engine into the running test process only; the app's settings and files are not touched.

The multilingual model downloads once from Hugging Face into backend/data/ocr-models/hub
(the same folder as today's models). After that everything runs offline.
"""

from __future__ import annotations

import os
from pathlib import Path

ENGINES = ("current", "multilingual", "combined", "by-language")
MULTILINGUAL_REPO = "Felix92/onnxtr-parseq-multilingual-v1"
# Pinned version of the model files, so every run (cloud and laptop) uses exactly the same model.
MULTILINGUAL_REVISION = "7d7329948dbcff02637a3eb9c14ae0c4440c5ed0"


def hub_dir(model_dir: str | Path) -> Path:
    return Path(model_dir) / "hub"


def multilingual_reader(model_dir: str | Path):
    """Download once (pinned version) and load the multilingual text reader."""
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault(
        "HF_HUB_DISABLE_XET", "1"
    )  # plain download, works behind more firewalls
    from onnxtr.models import from_hub

    return from_hub(
        MULTILINGUAL_REPO,
        revision=MULTILINGUAL_REVISION,
        cache_dir=str(hub_dir(model_dir)),
    )


def build(name: str):
    """-> an app OnnxTrEngine for the named engine (Django must be set up)."""
    from apps.documents.reading.ocr import OnnxTrEngine
    from django.conf import settings

    if name == "current":
        return OnnxTrEngine(
            settings.OCR_DET_ARCH, settings.OCR_RECO_ARCH, str(settings.OCR_MODEL_DIR)
        )
    if name == "combined":
        base = OnnxTrEngine(
            settings.OCR_DET_ARCH, settings.OCR_RECO_ARCH, str(settings.OCR_MODEL_DIR)
        )
        return CombinedEngine(base, multilingual_reader(settings.OCR_MODEL_DIR))
    if name == "by-language":
        base = OnnxTrEngine(
            settings.OCR_DET_ARCH, settings.OCR_RECO_ARCH, str(settings.OCR_MODEL_DIR)
        )
        return ByLanguageEngine(base, multilingual_reader(settings.OCR_MODEL_DIR))
    if name == "multilingual":
        reader = multilingual_reader(settings.OCR_MODEL_DIR)
        return OnnxTrEngine(settings.OCR_DET_ARCH, reader, str(settings.OCR_MODEL_DIR))
    raise ValueError(f"unknown OCR engine {name!r}; choose from {', '.join(ENGINES)}")


def use(name: str) -> str:
    """Build the engine and make it the one the app's read_with_ocr() uses in THIS process only."""
    from apps.documents.reading import ocr
    from django.conf import settings

    engine = build(name)
    with ocr._lock:
        ocr._engine = engine
    reco = (
        settings.OCR_RECO_ARCH
        if name == "current"
        else f"{MULTILINGUAL_REPO}@{MULTILINGUAL_REVISION[:7]}"
    )
    return f"OnnxTR {settings.OCR_DET_ARCH} + {reco}"


def vocab_has(name: str, chars: str) -> dict[str, bool]:
    """Which of these characters the engine's text reader can output at all."""
    from apps.documents.reading import ocr

    engine = ocr.get_engine()
    if isinstance(engine, CombinedEngine):
        vocab = (
            engine.base._predictor.reco_predictor.model.cfg["vocab"]
            + engine.extra_vocab
        )
    else:
        vocab = engine._predictor.reco_predictor.model.cfg["vocab"]
    return {c: c in vocab for c in chars}


# --- Combined engine -------------------------------------------------------------------------

import unicodedata

# How the current reader usually writes a letter it does not know
PLAIN = {"ß": ("ss", "B", "b", "8", "s"), "ẞ": ("SS", "B")}


def plain_forms(word: str) -> set[str]:
    """'Straße' -> {'Strasse', 'StraBe', 'Strabe', 'Stra8e'}; accents removed."""
    forms = [""]
    for ch in word:
        if ch in PLAIN:
            options = PLAIN[ch]
        else:
            base = "".join(
                c
                for c in unicodedata.normalize("NFKD", ch)
                if not unicodedata.combining(c)
            )
            options = (base or ch,)
        forms = [f + o for f in forms for o in options]
    return set(forms)


# Letters the current reader cannot output (ä ö ß are missing from its character set) or in
# practice never outputs (ü). French accents (é è à ç) are read well today, so they are not touched.
UPGRADE_LETTERS = set("äöüÄÖÜßẞ")
MIN_CONFIDENCE = 0.5
# English pages sometimes give one stray candidate ("are" -> "äre"). A German page gives many.
# So the upgrades are used only when a document has at least this many of them.
MIN_UPGRADES_PER_DOCUMENT = 3


def _split_punct(word: str) -> tuple[str, str, str]:
    """'(Stück),' -> ('(', 'Stück', '),')"""
    i, j = 0, len(word)
    while i < j and not word[i].isalnum():
        i += 1
    while j > i and not word[j - 1].isalnum():
        j -= 1
    return word[:i], word[i:j], word[j:]


def accent_upgrade(current: str, multilingual: str, confidence: float = 1.0) -> str:
    """Use the multilingual reading only if it is the current word plus ä ö ü ß, read with confidence.
    Only the letters change: the punctuation around the word always stays as the current reader saw it."""
    if multilingual == current or confidence < MIN_CONFIDENCE:
        return current
    pre, core, post = _split_punct(current)
    _, new_core, _ = _split_punct(multilingual)
    if not any(c in UPGRADE_LETTERS for c in new_core):
        return current
    if any(ord(c) > 127 and c not in UPGRADE_LETTERS for c in new_core):
        return current
    return pre + new_core + post if core and core in plain_forms(new_core) else current


class CombinedEngine:
    def __init__(self, base, multilingual_model):
        import numpy as np
        from onnxtr.models import recognition_predictor

        self.base = base
        self._np = np
        self._reco = recognition_predictor(arch=multilingual_model)
        self.extra_vocab = multilingual_model.cfg["vocab"]
        self.upgrades: list[
            tuple
        ] = []  # (current, new, conf new, conf current) for the report
        self.rejected: list[tuple] = []  # candidates not used (too few in the document)

    def _letter_crops(self, img, words):
        """Crops of the words that contain letters (numbers, amounts, IDs are never re-read)."""
        arr = self._np.asarray(img.convert("RGB"))
        h, w = arr.shape[:2]
        crops, targets = [], []
        for word in words:
            if not any(c.isalpha() for c in word.text):
                continue
            x0, y0, x1, y1 = word.box
            pad = 0.15 * (y1 - y0)
            a, b = max(int((x0 - pad / 4) * w), 0), min(int((x1 + pad / 4) * w) + 1, w)
            c, d = max(int((y0 - pad) * h), 0), min(int((y1 + pad) * h) + 1, h)
            if b - a > 2 and d - c > 2:
                crops.append(arr[c:d, a:b])
                targets.append(word)
        return crops, targets

    def read(self, images):
        pages = self.base.read(images)
        candidates = []
        for img, words in zip(images, pages, strict=True):
            arr = self._np.asarray(img.convert("RGB"))
            h, w = arr.shape[:2]
            crops, targets = [], []
            for word in words:
                if not any(c.isalpha() for c in word.text):
                    continue  # numbers, amounts and IDs always keep the current reading
                x0, y0, x1, y1 = word.box
                pad = 0.15 * (y1 - y0)
                a, b = (
                    max(int((x0 - pad / 4) * w), 0),
                    min(int((x1 + pad / 4) * w) + 1, w),
                )
                c, d = max(int((y0 - pad) * h), 0), min(int((y1 + pad) * h) + 1, h)
                if b - a > 2 and d - c > 2:
                    crops.append(arr[c:d, a:b])
                    targets.append(word)
            if not crops:
                continue
            for word, (text, conf) in zip(targets, self._reco(crops), strict=True):
                better = accent_upgrade(word.text, text, float(conf))
                if better != word.text:
                    candidates.append((word, better, round(float(conf), 3)))
        record = [
            (wd.text, new, conf, round(wd.confidence, 3))
            for wd, new, conf in candidates
        ]
        if len(candidates) >= MIN_UPGRADES_PER_DOCUMENT:
            for word, better, _conf in candidates:
                word.text = better
            self.upgrades += record
        else:
            self.rejected += record
        return pages


# Languages whose letters the current model cannot read (its vocab has no a-umlaut, o-umlaut or sharp s).
MULTILINGUAL_LANGUAGES = {"de"}


class ByLanguageEngine(CombinedEngine):
    """Like CombinedEngine, but the extra reading is done only when the page text is German
    (instead of the 'at least 3 upgrades' gate). Other languages: no extra work, same speed."""

    def read(self, images):
        from language_detect import with_langdetect

        pages = self.base.read(images)
        text = " ".join(w.text for words in pages for w in words)
        self.language = with_langdetect(text)
        if self.language not in MULTILINGUAL_LANGUAGES:
            return pages
        for img, words in zip(images, pages, strict=True):
            crops, targets = self._letter_crops(img, words)
            if not crops:
                continue
            for word, (text, conf) in zip(targets, self._reco(crops), strict=True):
                better = accent_upgrade(word.text, text, float(conf))
                if better != word.text:
                    self.upgrades.append(
                        (
                            word.text,
                            better,
                            round(float(conf), 3),
                            round(word.confidence, 3),
                        )
                    )
                    word.text = better
        return pages
