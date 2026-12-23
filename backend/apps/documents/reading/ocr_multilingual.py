"""
"By-language" OCR (L3, chosen in L2 on your laptop): German letters ä ö ü ß for German invoices.

Today's reader (parseq, French character set) has no ä, ö, ß. So:
1. Today's engine reads the page as before.
2. If the page text is German (offline language detection), a second reader
   (multilingual PARSeq, Apache-2.0, 97 MB, pinned version) reads each word with letters again.
3. Its reading is used ONLY when it is the same word with ä ö ü ß added (Burobedarf -> Bürobedarf).
   Numbers, amounts, IDs, punctuation and every other word keep today's reading.

English, Indian and French invoices get no extra work and the same result as before.
The model downloads once with `python manage.py download_ocr_models`; reading never downloads.
"""

from __future__ import annotations

import logging
import os
import unicodedata
from pathlib import Path

from PIL import Image

from . import Word

logger = logging.getLogger(__name__)

MULTILINGUAL_REPO = "Felix92/onnxtr-parseq-multilingual-v1"
# Pinned version of the model files: the one tested in L2 on your laptop.
MULTILINGUAL_REVISION = "7d7329948dbcff02637a3eb9c14ae0c4440c5ed0"
GERMAN_LETTERS = set("äöüÄÖÜßẞ")
MIN_CONFIDENCE = 0.5
REREAD_LANGUAGES = {"de"}
PLAIN = {"ß": ("ss", "B", "b", "8", "s"), "ẞ": ("SS", "B")}


def load_reader(model_dir: str | Path, download: bool = False):
    """The multilingual text reader from OCR_MODEL_DIR/hub. Offline unless download=True."""
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # plain download, works behind more firewalls
    from onnxtr.models import from_hub

    return from_hub(
        MULTILINGUAL_REPO,
        revision=MULTILINGUAL_REVISION,
        cache_dir=str(Path(model_dir) / "hub"),
        local_files_only=not download,
    )


def plain_forms(word: str) -> set[str]:
    """'Straße' -> {'Strasse', 'StraBe', ...}: how today's reader may have printed it."""
    forms = [""]
    for ch in word:
        if ch in PLAIN:
            options = PLAIN[ch]
        else:
            base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
            options = (base or ch,)
        forms = [f + o for f in forms for o in options]
    return set(forms)


def _split_punct(word: str) -> tuple[str, str, str]:
    i, j = 0, len(word)
    while i < j and not word[i].isalnum():
        i += 1
    while j > i and not word[j - 1].isalnum():
        j -= 1
    return word[:i], word[i:j], word[j:]


def accent_upgrade(current: str, multilingual: str, confidence: float = 1.0) -> str:
    """The multilingual reading only if it is the same word plus ä ö ü ß. Punctuation stays as read today."""
    if multilingual == current or confidence < MIN_CONFIDENCE:
        return current
    pre, core, post = _split_punct(current)
    new_core = _split_punct(multilingual)[1]
    if not any(c in GERMAN_LETTERS for c in new_core):
        return current
    if any(ord(c) > 127 and c not in GERMAN_LETTERS for c in new_core):
        return current
    return pre + new_core + post if core and core in plain_forms(new_core) else current


class ByLanguageEngine:
    def __init__(self, base, reader):
        import numpy as np
        from onnxtr.models import recognition_predictor

        self.base = base
        self._np = np
        self._reco = recognition_predictor(arch=reader)

    def _crops(self, img: Image.Image, words: list[Word]):
        arr = self._np.asarray(img.convert("RGB"))
        h, w = arr.shape[:2]
        crops, targets = [], []
        for word in words:
            if not any(c.isalpha() for c in word.text):
                continue  # numbers, amounts and IDs always keep today's reading
            x0, y0, x1, y1 = word.box
            pad = 0.15 * (y1 - y0)
            a, b = max(int((x0 - pad / 4) * w), 0), min(int((x1 + pad / 4) * w) + 1, w)
            c, d = max(int((y0 - pad) * h), 0), min(int((y1 + pad) * h) + 1, h)
            if b - a > 2 and d - c > 2:
                crops.append(arr[c:d, a:b])
                targets.append(word)
        return crops, targets

    def read(self, images: list[Image.Image]) -> list[list[Word]]:
        from ..country import detect_language

        pages = self.base.read(images)
        for img, words in zip(images, pages, strict=True):
            if detect_language(" ".join(w.text for w in words)) not in REREAD_LANGUAGES:
                continue
            crops, targets = self._crops(img, words)
            if not crops:
                continue
            for word, (text, conf) in zip(targets, self._reco(crops), strict=True):
                word.text = accent_upgrade(word.text, text, float(conf))
        return pages
