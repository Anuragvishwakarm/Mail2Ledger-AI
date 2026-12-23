"""D5 extraction + review and D6 Excel / CSV export, checked against the sample invoices' answer key."""

import csv
import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from apps.documents import extraction as ex
from apps.documents import jobs
from apps.documents.models import Document, DocumentStatus, Extraction, FileKind, OCRResult, TextMethod
from apps.documents.reading.layout import analyse_words

from .test_reading import api, fake_ocr, make_doc, run_all, storage_dir  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db
DATA = Path(__file__).parent / "data"
ME = "27AABCD1234E1Z5"  # the made-up company that buys / sells in every sample


def sample(name: str) -> bytes:
    return (DATA / name).read_bytes()


def import_samples(user) -> dict[str, Document]:
    docs = {
        name: make_doc(user, sample(name), name=name)
        for name in ("sample-purchase-invoice.pdf", "sample-sales-invoice.pdf", "sample-payment-receipt.pdf")
    }
    run_all()
    for d in docs.values():
        d.refresh_from_db()
    return docs


def scan_pages() -> list[dict]:
    j = json.loads((DATA / "sample-scan-ocr-words.json").read_text())
    return [{"page_number": 1, "layout": analyse_words(j["words"], j["width"], j["height"])}]


# --- Rules ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("₹ 1,083.00", 1083.0),
        ("Rs. 18,366/-", 18366.0),
        ("(INR) 27,140.00", 27140.0),
        ("CGST @9% 463.50", 463.5),
        ("-0.40", -0.4),
        ("(12.00)", -12.0),
        ("nothing", None),
    ],
)
def test_parse_amount(text, expected):
    assert ex.parse_amount(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("05-12-2026", "2026-12-05"),
        ("5/12/26", "2026-12-05"),
        ("2026-12-05", "2026-12-05"),
        ("5 Dec 2026", "2026-12-05"),
        ("05-Dec-26", "2026-12-05"),
        ("December 5, 2026", "2026-12-05"),
        ("31-02-2026", None),
    ],
)
def test_parse_date(text, expected):
    assert ex.parse_date(text) == expected


def test_gstin_check_digit_and_ocr_fix():
    assert ex.gstin_checksum_ok("27AAPFU0939F1ZV")
    assert not ex.gstin_checksum_ok("27AAPFU0939F1ZX")
    assert ex.fix_gstin("27AAPFUO939F1ZV") == "27AAPFU0939F1ZV"  # letter O read for zero


def test_scanned_invoice_values():
    d = ex.extract(scan_pages())
    assert d["number"] == "GPH-2026-0733" and d["date"] == "2026-12-03"
    assert d["seller_name"] == "Greenleaf Print House (SAMPLE)"
    assert (d["seller_gstin"], d["buyer_gstin"]) == ("27AAGFG5555P1Z9", ME)
    assert (d["taxable_value"], d["cgst"], d["sgst"], d["total"]) == (5150.0, 463.5, 463.5, 6077.0)
    assert len(d["line_items"]) == 2 and d["line_items"][1]["amount"] == 3200.0
    assert ex.classify(d, {ME}) == "purchase_invoice"


def test_email_text_invoice():
    from apps.documents.reading.layout import analyse_text

    text = (
        "Invoice No: E-77\nInvoice Date: 2 Dec 2026\nGSTIN: 27AAPFU0939F1ZV\nBill To: Demo Ledger Pvt Ltd\n"
        "Item | Qty | Rate | Amount\nConsulting | 1 | 1,000.00 | 1,000.00\nTaxable Value | 1,000.00\n"
        "IGST | 180.00\nTotal | 1,180.00"
    )
    d = ex.extract([{"layout": analyse_text(text)}])
    assert d["number"] == "E-77" and d["date"] == "2026-12-02" and d["total"] == 1180.0
    assert d["igst"] == 180.0 and d["buyer_name"] == "Demo Ledger Pvt Ltd"
    assert d["line_items"][0]["description"] == "Consulting"


def test_checks_find_wrong_totals():
    d = ex.empty() | {"doc_type": "invoice", "number": "1", "date": "2026-12-01"}
    d |= {"taxable_value": 100.0, "cgst": 9.0, "sgst": 8.0, "total": 150.0}
    warnings = ex.checks(d)
    assert any("CGST and SGST" in w for w in warnings)
    assert any("but the total is 150.00" in w for w in warnings)


def test_clean_keeps_types_and_limits():
    out = ex.clean({"doc_type": "hack", "total": "1,234.50", "date": "05/12/2026", "seller_gstin": " 27aapfu0939f1zv "})
    assert out["doc_type"] == "other" and out["total"] == 1234.5 and out["date"] == "2026-12-05"
    assert out["seller_gstin"] == "27AAPFU0939F1ZV"


# --- Worker + review ------------------------------------------------------------------------


def test_worker_finds_values_and_types(user):
    docs = import_samples(user)
    buy, sell, rcpt = docs.values()
    assert all(d.status == DocumentStatus.NEEDS_REVIEW for d in docs.values())
    assert (buy.document_type, sell.document_type, rcpt.document_type) == (
        "purchase_invoice",
        "sales_invoice",
        "payment_receipt",
    )
    d = buy.extraction.data
    assert (d["number"], d["date"], d["total"], len(d["line_items"])) == ("SST/2026-27/0418", "2026-12-05", 18366.0, 3)
    r = rcpt.extraction.data
    assert (r["against_invoice"], r["payment_mode"], r["payment_reference"], r["total"]) == (
        "SST/2026-27/0418",
        "NEFT",
        "EXMPN26342001875",
        18366.0,
    )
    assert sell.extraction.data["igst"] == 4140.0


def test_scan_gets_values_after_ocr(user):
    doc = make_doc(user, sample("sample-scanned-invoice.jpg"), kind=FileKind.IMAGE, mime="image/jpeg")
    run_all()  # fake OCR: no invoice values, but a document still needs review
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW and Extraction.objects.filter(document=doc).exists()


def test_review_get_and_save(api, user):  # noqa: F811
    doc = import_samples(user)["sample-purchase-invoice.pdf"]
    url = f"/api/v1/documents/{doc.pk}/extraction/"
    body = api.get(url).json()
    assert body["data"]["number"] == "SST/2026-27/0418" and body["status"] == "needs_review"

    data = body["data"] | {"number": "SST-0418-FIXED", "total": 18366}
    saved = api.put(url, {"data": data, "approve": True}, format="json").json()
    assert saved["data"]["number"] == "SST-0418-FIXED" and saved["edited"] and saved["status"] == "approved"
    assert saved["machine_data"]["number"] == "SST/2026-27/0418"

    jobs.extract_fields(doc)  # reading again keeps the user's values
    doc.refresh_from_db()
    assert doc.extraction.data["number"] == "SST-0418-FIXED" and doc.status == DocumentStatus.APPROVED


def test_review_rejects_bad_input_and_other_users(api, user, other_user):  # noqa: F811
    from rest_framework.test import APIClient

    doc = import_samples(user)["sample-purchase-invoice.pdf"]
    url = f"/api/v1/documents/{doc.pk}/extraction/"
    assert api.put(url, {"data": {"total": "lots"}}, format="json").status_code == 400
    bob = APIClient()
    bob.force_authenticate(other_user)
    assert bob.get(url).status_code == 404
    assert bob.put(url, {"data": {}}, format="json").status_code == 404


def test_approve_many_only_clean_documents(api, user):  # noqa: F811
    docs = import_samples(user)
    # Samples use made-up GSTINs, so their check digit fails: clear warnings to test the clean path.
    Extraction.objects.filter(document=docs["sample-sales-invoice.pdf"]).update(warnings=[])
    ids = [str(d.pk) for d in docs.values()]
    assert api.post("/api/v1/documents/approve/", {"ids": ids}, format="json").json() == {"approved": 1}
    assert Document.objects.filter(status=DocumentStatus.APPROVED).count() == 1


def test_list_shows_summary(api, user):  # noqa: F811
    import_samples(user)
    items = api.get("/api/v1/documents/").json()["results"]
    sale = next(i for i in items if i["document_type"] == "sales_invoice")
    assert sale["summary"]["party"] == "Bluewave Retail LLP (SAMPLE)" and sale["summary"]["total"] == 27140.0


# --- Export -----------------------------------------------------------------------------------


def test_excel_export(api, user):  # noqa: F811
    import_samples(user)
    resp = api.get("/api/v1/documents/export/?file=xlsx")
    assert resp.status_code == 200 and 'filename="mail2ledger-export-' in resp["Content-Disposition"]
    wb = load_workbook(io.BytesIO(resp.content))
    assert wb.sheetnames == ["Documents", "Line items", "Tax lines"]
    ws = wb["Documents"]
    header = [c.value for c in ws[1]]
    rows = [dict(zip(header, [c.value for c in r], strict=True)) for r in ws.iter_rows(min_row=2)]
    assert len(rows) == 3
    buy = next(r for r in rows if r["Number"] == "SST/2026-27/0418")
    assert buy["Type"] == "Purchase invoice" and buy["Total"] == 18366 and buy["CGST"] == 1083
    assert buy["Date"].date().isoformat() == "2026-12-05" and buy["Checked"] == "No"
    assert ws.cell(row=2, column=header.index("Total") + 1).number_format == "#,##0.00"
    assert wb["Line items"].max_row == 1 + 3 + 2  # header + items of the two invoices


def test_csv_export_and_filters(api, user):  # noqa: F811
    docs = import_samples(user)
    resp = api.get("/api/v1/documents/export/?file=csv")
    assert resp["Content-Type"].startswith("text/csv") and resp.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))
    assert {r["Number"] for r in rows} == {"SST/2026-27/0418", "DLP/INV/2026/1107", "SST/RCPT/0291"}
    sale = next(r for r in rows if r["Number"] == "DLP/INV/2026/1107")
    assert sale["IGST"] == "4140.00" and sale["Date"] == "01-12-2026"

    items = list(
        csv.DictReader(
            io.StringIO(api.get("/api/v1/documents/export/?file=csv&table=items").content.decode("utf-8-sig"))
        )
    )
    assert len(items) == 5 and items[0]["Description"].startswith("A4 Copier Paper")

    Extraction.objects.filter(document=docs["sample-payment-receipt.pdf"]).update(warnings=[])
    api.post("/api/v1/documents/approve/", {"ids": [str(docs["sample-payment-receipt.pdf"].pk)]}, format="json")
    only = api.get("/api/v1/documents/export/?file=csv&only_approved=true").content.decode("utf-8-sig")
    assert "SST/RCPT/0291" in only and "DLP/INV/2026/1107" not in only
    by_type = api.get("/api/v1/documents/export/?file=csv&document_type=sales_invoice").content.decode("utf-8-sig")
    assert "DLP/INV/2026/1107" in by_type and "SST/2026-27/0418" not in by_type


def test_export_never_writes_formulas(api, user):  # noqa: F811
    doc = import_samples(user)["sample-purchase-invoice.pdf"]
    data = doc.extraction.data | {"seller_name": '=HYPERLINK("http://evil.example","x")', "number": "+1-2"}
    api.put(f"/api/v1/documents/{doc.pk}/extraction/", {"data": data}, format="json")
    wb = load_workbook(io.BytesIO(api.get("/api/v1/documents/export/").content))
    values = [c for r in wb["Documents"].iter_rows(min_row=2) for c in r]
    cell = next(c for c in values if isinstance(c.value, str) and "HYPERLINK" in c.value)
    assert cell.data_type == "s"
    text = api.get("/api/v1/documents/export/?file=csv").content.decode("utf-8-sig")
    assert "'=HYPERLINK" in text.replace('""', '"') and "'+1-2" in text


def test_export_is_per_user(api, user, other_user):  # noqa: F811
    from rest_framework.test import APIClient

    import_samples(user)
    bob = APIClient()
    bob.force_authenticate(other_user)
    rows = list(csv.reader(io.StringIO(bob.get("/api/v1/documents/export/?file=csv").content.decode("utf-8-sig"))))
    assert len(rows) == 1  # header only


def test_unread_pages_are_not_extracted(user):
    doc = make_doc(user, sample("sample-scanned-invoice.jpg"), kind=FileKind.IMAGE, mime="image/jpeg")
    OCRResult.objects.create(document=doc, page_number=1, method=TextMethod.OCR_NEEDED)
    jobs.extract_fields(doc)
    assert not Extraction.objects.filter(document=doc).exists()
