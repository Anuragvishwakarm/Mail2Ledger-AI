"""Tiny synthetic test files, built in code (no real customer data)."""

import io

from PIL import Image, ImageDraw


def text_pdf(pages: list[list[tuple[float, float, str]]], width=595, height=842) -> bytes:
    """
    A real digital PDF with Helvetica text. Each page is a list of (x, y_from_top, text).
    Built by hand so the tests need no PDF-writing library.
    """
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_id = len(objects) + 1 + 2 * len(pages)  # reserved below
    kids = []
    for lines in pages:
        ops = ["BT", "/F1 11 Tf"]
        for x, y, text in lines:
            safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.append(f"1 0 0 1 {x} {height - y} Tm ({safe}) Tj")
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        page = add(
            b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R "
            b"/Resources << /Font << /F1 %d 0 R >> >> >>" % (pages_id, width, height, content, font)
        )
        kids.append(page)
    assert (
        add(b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids)))
        == pages_id
    )
    catalog = add(b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id)

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, catalog, xref))
    return out.getvalue()


INVOICE_LINES = [
    (50, 60, "SAMPLE Traders"),
    (50, 80, "GSTIN: 27AAKFS9876Q1Z2"),
    (400, 60, "Invoice No: SST-0418"),
    (400, 80, "Invoice Date: 05-12-2026"),
    (50, 200, "Taxable Value 16,200.00"),
    (50, 220, "Grand Total 18,366.00"),
]


def invoice_pdf(pages: int = 1) -> bytes:
    return text_pdf([INVOICE_LINES] * pages)


def picture(size=(800, 1000), fmt="PNG") -> bytes:
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((40, 40, 400, 80), outline="black")
    draw.text((50, 50), "SAMPLE INVOICE", fill="black")
    out = io.BytesIO()
    img.save(out, format=fmt)
    return out.getvalue()


def scanned_pdf() -> bytes:
    """An image-only PDF, like a scanner makes: no text inside."""
    img = Image.open(io.BytesIO(picture()))
    out = io.BytesIO()
    img.save(out, format="PDF", resolution=100)
    return out.getvalue()
