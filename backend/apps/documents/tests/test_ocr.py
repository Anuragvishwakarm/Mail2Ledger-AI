"""D3: OCR for scans and photos."""

from pathlib import Path

import pytest
from django.conf import settings as dj_settings
from PIL import Image

from apps.documents.reading import ReadError, Word
from apps.documents.reading import ocr as ocr_module
from apps.documents.reading.ocr import page_images, prepare, words_to_text

from .factories import invoice_pdf, picture, scanned_pdf

SAMPLE_SCAN = Path(__file__).parent / "data" / "sample-scanned-invoice.jpg"


def w(text, x0, y0, x1, y1, c=1.0):
    return Word(text, (x0, y0, x1, y1), c)


def test_words_to_text_rebuilds_lines_and_columns():
    words = [
        w("463.50", 0.85, 0.50, 0.92, 0.52),  # value on the right, listed first (as OCR blocks do)
        w("CGST", 0.60, 0.501, 0.66, 0.521),
        w("@9%", 0.67, 0.499, 0.71, 0.519),
        w("Invoice", 0.10, 0.10, 0.18, 0.12),
        w("No:", 0.19, 0.10, 0.22, 0.12),
    ]
    assert words_to_text(words) == "Invoice No:\nCGST @9%    463.50"


def test_words_to_text_straightens_tilted_pages():
    # A page tilted so text rises 0.03 per full width. "Amount" (far right) sits higher than
    # "Rate" next to it; without tilt correction it would land on the row above.
    def tw(text, x0, x1, row, line):
        y = 0.30 + row * 0.02 - 0.03 * (x0 + x1) / 2
        return Word(text, (x0, y - 0.006, x1, y + 0.006), 1.0, line)

    words = [
        tw("Invoice", 0.05, 0.15, 0, 1),
        tw("details", 0.16, 0.25, 0, 1),
        tw("here", 0.80, 0.90, 0, 2),
        tw("HSN", 0.05, 0.12, 1, 3),
        tw("Qty", 0.40, 0.45, 1, 3),
        tw("Rate", 0.60, 0.66, 1, 4),
        tw("Amount", 0.85, 0.95, 1, 4),
        tw("4911", 0.05, 0.12, 2, 5),
        tw("3", 0.42, 0.44, 2, 5),
        tw("650.00", 0.60, 0.68, 2, 6),
        tw("1,950.00", 0.85, 0.95, 2, 6),
    ]
    lines = words_to_text(words).splitlines()
    assert [line.split() for line in lines] == [
        ["Invoice", "details", "here"],
        ["HSN", "Qty", "Rate", "Amount"],
        ["4911", "3", "650.00", "1,950.00"],
    ]


def test_words_to_text_empty():
    assert words_to_text([]) == ""


def test_page_images_for_pdf_and_photo(settings):
    settings.OCR_RENDER_DPI = 100
    pages = page_images(invoice_pdf(pages=2), "pdf", 5)
    assert len(pages) == 2 and pages[0].mode == "RGB"
    assert pages[0].width == pytest.approx(595 * 100 / 72, abs=2)
    photo = page_images(picture((400, 300)), "image", 5)
    assert len(photo) == 1 and photo[0].size == (400, 300)


def test_page_images_limits_pages_and_bad_files():
    with pytest.raises(ReadError, match="limit is 1"):
        page_images(invoice_pdf(pages=2), "pdf", 1)
    with pytest.raises(ReadError):
        page_images(b"not an image", "image", 1)
    with pytest.raises(ReadError):
        page_images(b"%PDF-1.4 broken", "pdf", 1)


def test_prepare_shrinks_huge_photos():
    img = prepare(Image.new("RGB", (6000, 4000), "white"))
    assert max(img.size) == 3000


def test_scanned_pdf_renders_for_ocr():
    pages = page_images(scanned_pdf(), "pdf", 3)
    assert len(pages) == 1 and pages[0].width > 100


def test_missing_ocr_package_gives_clear_message(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("onnxtr"):
            raise ImportError("no onnxtr")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(ReadError, match="pip install"):
        ocr_module.OnnxTrEngine("fast_base", "parseq", "unused-model-dir")


def _models_available() -> Path | None:
    for base in (Path(dj_settings.OCR_MODEL_DIR), Path.home() / ".cache" / "onnxtr"):
        if list((base / "models").glob("rep_fast_base-*.onnx")) and list((base / "models").glob("parseq-*.onnx")):
            return base
    return None


@pytest.mark.skipif(_models_available() is None, reason="OCR models not downloaded (they download on first use)")
@pytest.mark.skipif(not SAMPLE_SCAN.exists(), reason="sample scan missing")
def test_real_ocr_reads_the_sample_scan(settings):
    """The real models on a synthetic scanned invoice (made-up company): key values must be exact."""
    settings.OCR_MODEL_DIR = _models_available()
    ocr_module._engine = None
    pages = ocr_module.read_with_ocr(SAMPLE_SCAN.read_bytes(), "image", 1)
    text = pages[0].text
    for expected in ["GPH-2026-0733", "03-12-2026", "27AAGFG5555P1Z9", "5,150.00", "463.50", "6,077.00"]:
        assert expected in text, expected
    assert any("Grand Total" in line and "6,077.00" in line for line in text.splitlines())
    confidences = [w.confidence for w in pages[0].words]
    assert sum(confidences) / len(confidences) > 0.8
