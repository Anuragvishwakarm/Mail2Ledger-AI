"""
OCR for scans and photos: text detection + text recognition.

Engine: OnnxTR (Apache-2.0), which runs docTR's open-source models on ONNX Runtime.
It is the same docTR model family as in the plan, but needs no PyTorch, so it installs
quickly on Windows and runs well on a normal CPU.

- Detection model (finds where words are):    fast_base   (OCR_DET_ARCH)
- Recognition model (reads each word):         parseq      (OCR_RECO_ARCH)

Models download once (about 135 MB) into OCR_MODEL_DIR, then work offline.
Everything is behind OcrEngine, so a model we train ourselves later can replace it.
"""

import io
import logging
import os
import threading
from statistics import median
from typing import Protocol

import pypdfium2 as pdfium
from django.conf import settings
from PIL import Image, ImageOps

from . import PageText, ReadError, Word

logger = logging.getLogger(__name__)

MAX_SIDE = 3000  # pixels; bigger photos are scaled down (OCR gets slower, not better)


class OcrEngine(Protocol):
    def read(self, images: list[Image.Image]) -> list[list[Word]]:
        """Words (with 0-1 boxes and confidence) for each image, in the same order."""


class OnnxTrEngine:
    def __init__(self, det_arch: str, reco_arch: str, model_dir: str):
        try:
            import numpy as np
            from onnxtr.models import ocr_predictor
        except ImportError as exc:
            raise ReadError(
                "OCR is not installed. In the backend window run: pip install -r requirements\\dev.txt"
            ) from exc
        os.environ["ONNXTR_CACHE_DIR"] = model_dir  # read by OnnxTR when it downloads models
        os.environ.setdefault("TQDM_DISABLE", "1")
        self._np = np
        try:
            self._predictor = ocr_predictor(det_arch=det_arch, reco_arch=reco_arch, assume_straight_pages=True)
        except Exception as exc:  # first-time model download failed, etc.
            raise RuntimeError("Could not load the OCR models (they download once from the internet).") from exc

    def read(self, images: list[Image.Image]) -> list[list[Word]]:
        arrays = [self._np.asarray(img.convert("RGB")) for img in images]
        result = self._predictor(arrays)
        pages = []
        for page in result.pages:
            words = []
            line_id = 0
            for block in page.blocks:
                for line in block.lines:
                    line_id += 1
                    for w in line.words:
                        (x0, y0), (x1, y1) = w.geometry
                        text = w.value.strip()
                        if text:
                            words.append(Word(text, (x0, y0, x1, y1), float(w.confidence), line_id))
            pages.append(words)
        return pages


_engine: OcrEngine | None = None
_lock = threading.Lock()


def _build(download: bool = False) -> OcrEngine:
    base = OnnxTrEngine(settings.OCR_DET_ARCH, settings.OCR_RECO_ARCH, str(settings.OCR_MODEL_DIR))
    if settings.OCR_ENGINE != "by-language":
        return base
    from .ocr_multilingual import ByLanguageEngine, load_reader

    try:
        reader = load_reader(settings.OCR_MODEL_DIR, download=download)
    except Exception as exc:  # noqa: BLE001  (not downloaded yet, or a broken download)
        if download:
            raise RuntimeError("Could not download the German OCR model (97 MB, once).") from exc
        logger.warning(
            "German OCR model not found in %s, so ä ö ü ß are not read. Run: python manage.py download_ocr_models",
            settings.OCR_MODEL_DIR,
        )
        return base
    return ByLanguageEngine(base, reader)


def get_engine(download: bool = False) -> OcrEngine:
    """
    OCR_ENGINE=by-language (default): today's engine, plus German letters for German pages (L2/L3).
    OCR_ENGINE=current: today's engine only.
    """
    global _engine
    with _lock:
        if _engine is None or download:
            logger.info(
                "Loading OCR models (%s + %s, engine %s)",
                settings.OCR_DET_ARCH,
                settings.OCR_RECO_ARCH,
                settings.OCR_ENGINE,
            )
            _engine = _build(download)
        return _engine


# --- Page pictures -------------------------------------------------------------------


def prepare(img: Image.Image) -> Image.Image:
    """Upright, RGB, not too large. Gentle contrast fix for grey photocopies."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE))
    return ImageOps.autocontrast(img, cutoff=1)


def page_images(data: bytes, kind: str, max_pages: int) -> list[Image.Image]:
    if kind == "image":
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.load()
                return [prepare(img)]
        except Exception as exc:
            raise ReadError("This image file could not be opened.") from exc
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise ReadError("This PDF file could not be opened.") from exc
    try:
        if len(pdf) > max_pages:
            raise ReadError(f"This PDF has {len(pdf)} pages. The limit is {max_pages}.")
        scale = settings.OCR_RENDER_DPI / 72
        return [prepare(pdf[i].render(scale=scale).to_pil()) for i in range(len(pdf))]
    finally:
        pdf.close()


# --- Words to lines ----------------------------------------------------------------------


def _centre(w: Word) -> tuple[float, float]:
    return (w.box[0] + w.box[2]) / 2, (w.box[1] + w.box[3]) / 2


def page_tilt(words: list[Word]) -> float:
    """
    How much the text slopes (change in y per unit of x), measured on the OCR's own
    lines. Scans and phone photos are rarely perfectly straight; without this, a
    long row such as "HSN/SAC Qty Rate Amount" drifts into the row above.
    """
    lines: dict[int, list[Word]] = {}
    for w in words:
        if w.line >= 0:
            lines.setdefault(w.line, []).append(w)
    slopes = []
    for group in lines.values():
        if len(group) < 2:
            continue
        group = sorted(group, key=lambda w: w.box[0])
        (xa, ya), (xb, yb) = _centre(group[0]), _centre(group[-1])
        if xb - xa > 0.05:
            slopes.append((yb - ya) / (xb - xa))
    if len(slopes) < 3:
        return 0.0
    tilt = median(slopes)
    return tilt if abs(tilt) < 0.2 else 0.0  # more than ~11 degrees: not a tilt we can trust


def words_to_text(words: list[Word]) -> str:
    """
    Put words that sit on the same line together, left to right, top to bottom.
    OCR returns words grouped by blocks, which splits "CGST @9%" from its amount
    on the right; lines keep a label and its value together. The page tilt is
    taken out first, so slightly rotated scans still give straight lines.
    """
    if not words:
        return ""
    tilt = page_tilt(words)

    def level(w: Word) -> float:
        x, y = _centre(w)
        return y - tilt * x

    heights = [w.box[3] - w.box[1] for w in words]
    tolerance = max(median(heights) * 0.5, 1e-4)
    rows: list[list[Word]] = []
    for w in sorted(words, key=level):
        centre = level(w)
        if rows:
            last = rows[-1]
            last_centre = sum(level(x) for x in last) / len(last)
            if abs(centre - last_centre) <= tolerance:
                last.append(w)
                continue
        rows.append([w])
    lines = []
    for row in rows:
        row.sort(key=lambda w: w.box[0])
        parts = [row[0].text]
        for prev, cur in zip(row, row[1:], strict=False):
            gap = cur.box[0] - prev.box[2]
            # A wide gap (separate columns) becomes several spaces so columns stay visible.
            parts.append("    " if gap > tolerance * 6 else " ")
            parts.append(cur.text)
        lines.append("".join(parts))
    return "\n".join(lines)


def read_with_ocr(data: bytes, kind: str, max_pages: int) -> list[PageText]:
    images = page_images(data, kind, max_pages)
    results = get_engine().read(images)
    pages = []
    for number, (img, words) in enumerate(zip(images, results, strict=True), start=1):
        pages.append(PageText(number, float(img.width), float(img.height), words_to_text(words), words))
    return pages
