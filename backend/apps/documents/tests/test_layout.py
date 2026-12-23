"""D4: layout understanding on the synthetic sample invoices (made-up companies)."""

import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.documents import jobs
from apps.documents.models import DocumentStatus, FileKind, JobStep
from apps.documents.reading.email_text import html_to_text
from apps.documents.reading.layout import analyse_text, analyse_words, clean_token
from apps.documents.reading.pdf_text import read_pdf

DATA = Path(__file__).parent / "data"


def pdf_layout(name):
    pages, _, _ = read_pdf((DATA / name).read_bytes(), 5)
    p = pages[0]
    return analyse_words([w.as_json() for w in p.words], p.width, p.height)


def scan_layout():
    d = json.loads((DATA / "sample-scan-ocr-words.json").read_text())
    return analyse_words(d["words"], d["width"], d["height"]), d


def fields(layout):
    out = {}
    for f in layout["fields"]:
        out.setdefault(f["key"], []).append(f["value"])
    return out


def test_purchase_invoice_fields():
    f = fields(pdf_layout("sample-purchase-invoice.pdf"))
    assert f["Invoice No"] == ["SST/2026-27/0418"]
    assert f["Invoice Date"] == ["05-12-2026"]
    assert f["GSTIN"] == ["27AAKFS9876Q1Z2", "27AABCD1234E1Z5"]  # seller first, then buyer
    assert f["Bill To"] == ["Demo Ledger Pvt Ltd\nOffice 4, Sample Business Park\nAndheri East, Mumbai 400069"]
    assert f["Taxable Value"] == ["16,200.00"]
    assert f["CGST"] == ["1,083.00"] and f["SGST"] == ["1,083.00"]
    assert f["Grand Total (INR)"] == ["18,366.00"]


def test_purchase_invoice_table():
    tables = pdf_layout("sample-purchase-invoice.pdf")["tables"]
    assert len(tables) == 1
    t = tables[0]
    assert t["header"] == ["#", "Description", "HSN/SAC", "Qty", "Rate", "GST %", "Amount"]
    assert t["rows"] == [
        ["1", "A4 Copier Paper 75 GSM (box of 5 reams)", "4802", "10", "1,250.00", "12%", "12,500.00"],
        ["2", "Ball Pens Blue (pack of 50)", "9608", "4", "450.00", "18%", "1,800.00"],
        ["3", "Box Files Lever Arch", "4820", "20", "95.00", "18%", "1,900.00"],
    ]
    x0, y0, x1, y1 = t["box"]
    assert 0 < x0 < x1 <= 1 and 0 < y0 < y1 <= 1


def test_sales_invoice_and_receipt():
    f = fields(pdf_layout("sample-sales-invoice.pdf"))
    assert f["Invoice No"] == ["DLP/INV/2026/1107"] and f["IGST @18%"] == ["4,140.00"]
    assert f["Place of Supply"] == ["Karnataka (29)"]
    r = fields(pdf_layout("sample-payment-receipt.pdf"))
    assert r["Receipt No"] == ["SST/RCPT/0291"] and r["Against Invoice"] == ["SST/2026-27/0418"]
    assert r["Payment Mode"] == ["NEFT"] and r["UTR / Reference No"] == ["EXMPN26342001875"]
    assert r["Amount Received (INR)"] == ["18,366.00"]
    assert r["Received From"][0].startswith("Demo Ledger Pvt Ltd")


def test_scanned_invoice_ocr_words():
    layout, d = scan_layout()
    f = fields(layout)
    assert f["Invoice No"] == ["GPH-2026-0733"] and f["GSTIN"] == ["27AAGFG5555P1Z9", "27AABCD1234E1Z5"]
    assert f["CGST @9%"] == ["463.50"] and f["Grand Total (INR)"] == ["6,077.00"]
    rows = layout["tables"][0]["rows"]
    # OCR read "2'" and "1:" on the tilted scan; the layout cleans these marks off numbers.
    assert rows[1][:4] == ["2", "Letterhead printing A4 (1000 pcs)", "4911", "1"]
    # The big "SAMPLE" watermark letters are left out.
    ignored = [d["words"][i]["t"] for i in layout["ignored"]]
    assert ignored and all(len(t) <= 8 for t in ignored)
    assert all("SANN" not in line["text"] for line in layout["lines"])


def test_blocks_group_addresses_and_tables():
    blocks = pdf_layout("sample-purchase-invoice.pdf")["blocks"]
    texts = [b["text"] for b in blocks]
    assert any(t.startswith("Sunrise Stationery Traders (SAMPLE)\n12 Example Market Road") for t in texts)
    assert sum(1 for b in blocks if b["kind"] == "table") == 1
    tops = [b["box"][1] for b in blocks]
    assert tops == sorted(tops)  # reading order: top to bottom


def test_email_text_layout():
    text = html_to_text(
        "<p>Invoice No: INV-9 Date: 01-12-2026</p><table><tr><th>Item</th><th>Qty</th><th>Amount</th></tr>"
        "<tr><td>Consulting</td><td>1</td><td>10,000.00</td></tr><tr><td>Total</td><td>11,800.00</td></tr></table>"
    )
    layout = analyse_text(text)
    f = fields(layout)
    assert f["Invoice No"] == ["INV-9"] and f["Date"] == ["01-12-2026"] and f["Total"] == ["11,800.00"]
    assert layout["tables"][0]["header"] == ["Item", "Qty", "Amount"]
    assert layout["tables"][0]["rows"][0] == ["Consulting", "1", "10,000.00"]


def test_clean_token():
    assert clean_token("1:") == "1" and clean_token("2'") == "2" and clean_token("3,200.00") == "3,200.00"
    assert clean_token("INV-1:") == "INV-1:"


def test_empty_page():
    layout = analyse_words([], 595, 842)
    assert layout["lines"] == [] and layout["tables"] == [] and layout["fields"] == []


# --- In the worker ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def storage_dir(settings, tmp_path):
    settings.DOCUMENT_STORAGE_DIR = tmp_path / "documents"


@pytest.mark.django_db
def test_worker_saves_layout_and_rebuild_command(user):
    from .test_reading import make_doc, run_all

    doc = make_doc(user, (DATA / "sample-purchase-invoice.pdf").read_bytes())
    run_all()
    page = doc.pages.get()
    assert page.layout["version"] == 1 and page.layout["tables"][0]["rows"][0][0] == "1"

    page.layout = {}
    page.save()
    out = StringIO()
    call_command("rebuild_layout", stdout=out)
    assert "Queued 1" in out.getvalue()
    run_all()
    page.refresh_from_db()
    doc.refresh_from_db()
    assert page.layout["fields"] and doc.status == DocumentStatus.NEEDS_REVIEW
    assert doc.jobs.filter(step=JobStep.LAYOUT).count() == 1


@pytest.mark.django_db
def test_email_document_gets_text_layout(user):
    from .test_reading import make_doc, run_all

    doc = make_doc(user, b"<p>Invoice No: E-1</p>", kind=FileKind.EMAIL_BODY, mime="text/html")
    run_all()
    assert doc.pages.get().layout["fields"][0]["value"] == "E-1"
    assert jobs.page_layout("ocr_needed", "", [], 0, 0) == {}
