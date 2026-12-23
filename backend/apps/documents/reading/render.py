"""Page images for the screen (pypdfium2 for PDFs, Pillow for photos). Nothing is written to disk."""

import io

import pypdfium2 as pdfium
from PIL import Image, ImageOps

from . import ReadError

MAX_SIDE = 1600  # pixels: sharp enough to read, small enough to send quickly
Image.MAX_IMAGE_PIXELS = 80_000_000  # refuse decompression bombs


def _png(img: Image.Image) -> bytes:
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


def image_size(data: bytes) -> tuple[int, int]:
    try:
        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)
            return img.size
    except Exception as exc:
        raise ReadError("This image file could not be opened.") from exc


def render_page(data: bytes, kind: str, page_number: int) -> bytes:
    if kind == "image":
        if page_number != 1:
            raise ReadError("Images have one page.")
        try:
            with Image.open(io.BytesIO(data)) as img:
                return _png(ImageOps.exif_transpose(img))
        except ReadError:
            raise
        except Exception as exc:
            raise ReadError("This image file could not be opened.") from exc
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise ReadError("This PDF file could not be opened.") from exc
    try:
        if not 1 <= page_number <= len(pdf):
            raise ReadError("Page not found.")
        page = pdf[page_number - 1]
        longest = max(page.get_width(), page.get_height())
        scale = min(3.0, MAX_SIDE / longest)
        return _png(page.render(scale=scale).to_pil())
    finally:
        pdf.close()
