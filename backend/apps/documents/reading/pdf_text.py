"""
Digital PDFs: read the text and word positions stored inside the PDF (pdfplumber, MIT).
No OCR is needed for these, so it is fast and exact. A PDF with (almost) no text
is a scan and is sent to OCR instead.
"""

import io
import logging

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError

from . import PageText, ReadError, Word

logger = logging.getLogger(__name__)

# Fewer real characters than this per page means the PDF is a scanned image.
MIN_CHARS_PER_PAGE = 25


def _is_password_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    return isinstance(exc, PDFPasswordIncorrect) or "password" in name or "encrypt" in str(exc).lower()


def _is_level(char: dict) -> bool:
    """True for normal horizontal text (pdfminer's own "upright" flag misses slanted text)."""
    a, b, c, d = (char.get("matrix") or (1, 0, 0, 1, 0, 0))[:4]
    return abs(b) <= 0.05 * abs(a) and abs(c) <= 0.05 * abs(d) and a > 0


def read_pdf(data: bytes, max_pages: int) -> tuple[list[PageText], int, bool]:
    """
    Returns (pages, page_count, has_text). has_text is False for scanned PDFs, whose
    pages then still carry their size (for OCR later) but no words.
    """
    try:
        pdf = pdfplumber.open(io.BytesIO(data))
    except Exception as exc:  # pdfminer raises many types for broken or locked files
        if _is_password_error(exc):
            raise ReadError("This PDF is protected with a password, so it cannot be read.") from exc
        if isinstance(exc, PDFSyntaxError):
            raise ReadError("This PDF file is damaged and cannot be opened.") from exc
        raise ReadError("This PDF file could not be opened.") from exc

    with pdf:
        page_count = len(pdf.pages)
        if page_count == 0:
            raise ReadError("This PDF has no pages.")
        if page_count > max_pages:
            raise ReadError(f"This PDF has {page_count} pages. The limit is {max_pages}.")
        pages: list[PageText] = []
        total_chars = 0
        for number, raw_page in enumerate(pdf.pages, start=1):
            w, h = float(raw_page.width), float(raw_page.height)
            # Drop rotated text such as "PAID" / "SAMPLE" / "ORIGINAL" watermarks: they
            # break into single letters and mix into the real lines.
            page = raw_page.filter(lambda obj: obj.get("object_type") != "char" or _is_level(obj))
            words = []
            for item in page.extract_words(keep_blank_chars=False, use_text_flow=False, x_tolerance=1.5):
                text = item["text"].strip()
                if not text:
                    continue
                box = (
                    max(0.0, item["x0"] / w),
                    max(0.0, item["top"] / h),
                    min(1.0, item["x1"] / w),
                    min(1.0, item["bottom"] / h),
                )
                words.append(Word(text, box, 1.0))
            text = page.extract_text(layout=False) or ""
            total_chars += sum(1 for ch in text if not ch.isspace())
            pages.append(PageText(number, w, h, text, words))

    has_text = total_chars >= MIN_CHARS_PER_PAGE * page_count
    if not has_text:
        for p in pages:
            p.text, p.words = "", []
    return pages, page_count, has_text
