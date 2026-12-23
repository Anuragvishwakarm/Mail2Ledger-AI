"""D2: background worker + reading digital PDFs and email text."""

from datetime import timedelta
from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command
from django.utils import timezone
from pdfminer.pdfdocument import PDFPasswordIncorrect
from rest_framework.test import APIClient

from apps.documents import jobs, storage
from apps.documents.models import (
    Document,
    DocumentStatus,
    EmailMessage,
    FileKind,
    JobStatus,
    OCRResult,
    ProcessingJob,
    SourceFile,
    TextMethod,
)
from apps.documents.reading.email_text import html_to_text

from .factories import invoice_pdf, picture, scanned_pdf

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def storage_dir(settings, tmp_path):
    settings.DOCUMENT_STORAGE_DIR = tmp_path / "documents"
    return settings.DOCUMENT_STORAGE_DIR


@pytest.fixture(autouse=True)
def fake_ocr(monkeypatch):
    """Fast stand-in for the OCR models (the real one is tested in test_ocr.py)."""
    from apps.documents.reading import Word

    class Fake:
        calls = 0

        def read(self, images):
            Fake.calls += 1
            return [[Word("SCANNED", (0.1, 0.1, 0.3, 0.12), 0.97), Word("TEXT", (0.32, 0.1, 0.4, 0.12), 0.6)]] * len(
                images
            )

    monkeypatch.setattr("apps.documents.reading.ocr.get_engine", lambda: Fake())
    return Fake


def make_doc(user, data: bytes, kind=FileKind.PDF, mime="application/pdf", name="invoice.pdf") -> Document:
    """A document as D1 import leaves it: saved encrypted, one queued job."""
    email = EmailMessage.objects.create(user=user, provider_message_id=f"m{SourceFile.objects.count()}")
    import hashlib

    source = SourceFile.objects.create(
        user=user,
        email_message=email,
        part_id="2",
        kind=kind,
        filename=name,
        mime_type=mime,
        size_bytes=len(data),
        sha256=hashlib.sha256(data + str(SourceFile.objects.count()).encode()).hexdigest(),
        storage_path=storage.save(user.pk, data),
    )
    doc = Document.objects.create(user=user, source_file=source)
    jobs.enqueue(doc)
    return doc


def run_all():
    while jobs.process_next():
        pass


# --- Reading ------------------------------------------------------------------------


def test_digital_pdf_text_and_word_boxes(user):
    doc = make_doc(user, invoice_pdf(pages=2))
    run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW
    assert doc.text_method == TextMethod.PDF_TEXT
    assert doc.page_count == 2
    pages = list(doc.pages.all())
    assert [p.page_number for p in pages] == [1, 2]
    assert "Invoice No: SST-0418" in pages[0].text and "18,366.00" in pages[0].text
    words = {w["t"]: w for w in pages[0].words}
    x0, y0, x1, y1 = words["SST-0418"]["b"]
    assert 0.6 < x0 < x1 < 1 and 0 < y0 < y1 < 0.2  # top right of the page
    assert words["SAMPLE"]["b"][0] < 0.2  # top left
    job = doc.jobs.get()
    assert job.status == JobStatus.DONE and job.attempts == 1 and job.duration_ms is not None


def test_scanned_pdf_goes_to_ocr(user, fake_ocr):
    doc = make_doc(user, scanned_pdf())
    assert jobs.process_next()  # step 1: no text inside, so OCR is queued
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.WAITING and doc.text_method == TextMethod.OCR_NEEDED
    assert doc.jobs.filter(step="ocr", status=JobStatus.QUEUED).exists()
    run_all()  # step 2: OCR
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW and doc.text_method == TextMethod.OCR
    page = doc.pages.get()
    assert page.method == TextMethod.OCR and page.text == "SCANNED TEXT"
    assert page.words[1] == {"t": "TEXT", "b": [0.32, 0.1, 0.4, 0.12], "c": 0.6}
    assert page.width > 0


def test_image_goes_to_ocr(user):
    doc = make_doc(user, picture((640, 480)), kind=FileKind.IMAGE, mime="image/png", name="photo.png")
    run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW and doc.text_method == TextMethod.OCR
    page = doc.pages.get()
    assert (page.width, page.height) == (640, 480)


def test_email_html_keeps_table_rows(user):
    html = (
        b"<html><head><style>p{color:red}</style></head><body><p>Dear customer,</p>"
        b"<table><tr><th>Item</th><th>Amount</th></tr><tr><td>Consulting</td><td>10,000.00</td></tr></table>"
        b"<p>Total&nbsp;payable: 11,800.00</p><script>alert(1)</script></body></html>"
    )
    doc = make_doc(user, html, kind=FileKind.EMAIL_BODY, mime="text/html", name="email-text.html")
    run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW and doc.text_method == TextMethod.EMAIL_TEXT
    text = doc.pages.get().text
    assert "Item | Amount" in text and "Consulting | 10,000.00" in text
    assert "Total payable: 11,800.00" in text
    assert "alert" not in text and "color" not in text


def test_plain_text_email(user):
    doc = make_doc(user, b"Invoice 42\n\n\n\nTotal 500", kind=FileKind.EMAIL_BODY, mime="text/plain")
    run_all()
    assert OCRResult.objects.get(document=doc).text == "Invoice 42\n\nTotal 500"


def test_slanted_watermark_is_ignored(user):
    from .factories import text_pdf

    pdf = text_pdf([[(50, 60, "Invoice No: W-1 dated 05-12-2026 from SAMPLE Traders")]])
    # Add a 35 degree "PAID" watermark to the content stream.
    pdf = pdf.replace(b"ET", b"0.819 0.574 -0.574 0.819 200 400 Tm (PAID) Tj\nET", 1)
    from apps.documents.reading.pdf_text import read_pdf

    # The xref offsets are now slightly off; pdfminer repairs that.
    pages, _, _ = read_pdf(pdf, 5)
    assert "Invoice No: W-1" in pages[0].text and "PAID" not in pages[0].text
    assert all(w.text != "PAID" for w in pages[0].words)


def test_html_to_text_handles_br_and_nested_blocks():
    assert html_to_text("<div>A<br>B</div><div><p>C</p></div>") == "A\nB\nC"


# --- Failures and retries ------------------------------------------------------------------


def test_password_protected_pdf_fails_with_clear_message(user):
    doc = make_doc(user, invoice_pdf())
    with mock.patch("apps.documents.reading.pdf_text.pdfplumber.open", side_effect=PDFPasswordIncorrect()):
        run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.FAILED
    assert "password" in doc.error_message
    assert doc.jobs.get().attempts == 1  # a bad file is not retried


def test_damaged_pdf_fails(user):
    doc = make_doc(user, b"%PDF-1.4\nthis is not really a pdf")
    run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.FAILED and "PDF" in doc.error_message


def test_too_many_pages_fails(user, settings):
    settings.DOCUMENT_MAX_PAGES = 1
    doc = make_doc(user, invoice_pdf(pages=2))
    run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.FAILED and "limit is 1" in doc.error_message


def test_missing_file_fails_without_retry(user, storage_dir):
    doc = make_doc(user, invoice_pdf())
    storage.delete(doc.source_file.storage_path)
    run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.FAILED and "could not be opened" in doc.error_message


def test_unexpected_error_is_retried_then_fails(user):
    doc = make_doc(user, invoice_pdf())
    with mock.patch.dict(jobs.HANDLERS, {"extract_text": mock.Mock(side_effect=RuntimeError("boom"))}):
        assert jobs.process_next()
        job = doc.jobs.get()
        assert job.status == JobStatus.QUEUED and job.attempts == 1 and job.run_after > timezone.now()
        doc.refresh_from_db()
        assert doc.status == DocumentStatus.WAITING
        for _ in range(2):  # make it due again, twice more
            ProcessingJob.objects.update(run_after=timezone.now())
            jobs.process_next()
    job.refresh_from_db()
    doc.refresh_from_db()
    assert job.status == JobStatus.FAILED and job.attempts == 3
    assert doc.status == DocumentStatus.FAILED and "Retry" in doc.error_message
    assert "boom" not in doc.error_message  # internal details stay in the server log


def test_jobs_not_due_yet_wait(user):
    doc = make_doc(user, invoice_pdf())
    ProcessingJob.objects.update(run_after=timezone.now() + timedelta(minutes=5))
    assert jobs.process_next() is False
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.WAITING


def test_stuck_running_jobs_are_put_back(user):
    doc = make_doc(user, invoice_pdf())
    ProcessingJob.objects.update(status=JobStatus.RUNNING, started_at=timezone.now() - timedelta(hours=1))
    assert jobs.recover_stuck() == 1
    run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW


def test_skip_locked_claim_does_not_double_take(user):
    make_doc(user, invoice_pdf())
    first = jobs.claim_next()
    assert first is not None
    assert jobs.claim_next() is None  # already running


def test_run_worker_once_command(user):
    doc = make_doc(user, invoice_pdf())
    out = StringIO()
    call_command("run_worker", "--once", stdout=out)
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW
    assert "Jobs run: 1" in out.getvalue()


def test_worker_logs_hold_no_document_text(user, caplog):
    make_doc(user, invoice_pdf(), name="secret-vendor-invoice.pdf")
    with caplog.at_level("DEBUG"):
        run_all()
    assert "SST-0418" not in caplog.text and "secret-vendor" not in caplog.text and "18,366" not in caplog.text


# --- API ---------------------------------------------------------------------------


@pytest.fixture
def api(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def test_text_endpoint(api, user):
    doc = make_doc(user, invoice_pdf())
    assert api.get(f"/api/v1/documents/{doc.pk}/text/").json() == []
    run_all()
    pages = api.get(f"/api/v1/documents/{doc.pk}/text/").json()
    assert pages[0]["method"] == "pdf_text" and pages[0]["method_label"] == "Text from the PDF"
    assert "SST-0418" in pages[0]["text"] and {"t", "b", "c"} <= set(pages[0]["words"][0])


def test_list_shows_status_and_notes(api, user):
    make_doc(user, invoice_pdf())
    item = api.get("/api/v1/documents/").json()["results"][0]
    assert item["status"] == "waiting" and "run_worker" in item["note"]
    run_all()
    item = api.get("/api/v1/documents/").json()["results"][0]
    assert item["status_label"] == "Needs review" and item["page_count"] == 1 and item["note"] == ""
    make_doc(user, scanned_pdf())
    jobs.process_next()
    scan = api.get("/api/v1/documents/").json()["results"][0]
    assert scan["text_method"] == "ocr_needed" and "OCR" in scan["note"]
    run_all()
    scan = api.get("/api/v1/documents/").json()["results"][0]
    assert scan["status"] == "needs_review" and scan["text_method_label"] == "OCR"


def test_page_image_for_pdf_and_photo(api, user):
    doc = make_doc(user, invoice_pdf(pages=2))
    res = api.get(f"/api/v1/documents/{doc.pk}/pages/2/image/")
    assert res.status_code == 200 and res["Content-Type"] == "image/png"
    assert res.content.startswith(b"\x89PNG")
    assert api.get(f"/api/v1/documents/{doc.pk}/pages/3/image/").status_code == 404
    photo = make_doc(user, picture(), kind=FileKind.IMAGE, mime="image/png", name="p.png")
    assert api.get(f"/api/v1/documents/{photo.pk}/pages/1/image/").status_code == 200
    body = make_doc(user, b"<p>hi</p>", kind=FileKind.EMAIL_BODY, mime="text/html", name="e.html")
    assert api.get(f"/api/v1/documents/{body.pk}/pages/1/image/").status_code == 404


def test_retry_failed_document(api, user):
    doc = make_doc(user, invoice_pdf())
    with mock.patch("apps.documents.reading.pdf_text.pdfplumber.open", side_effect=PDFPasswordIncorrect()):
        run_all()
    assert api.post(f"/api/v1/documents/{doc.pk}/retry/").json()["status"] == "waiting"
    run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW and doc.jobs.count() == 2
    assert api.post(f"/api/v1/documents/{doc.pk}/retry/").status_code == 409  # not failed now


def test_other_user_cannot_read_text_or_images(user, other_user):
    doc = make_doc(user, invoice_pdf())
    run_all()
    bob = APIClient()
    bob.force_authenticate(other_user)
    assert bob.get(f"/api/v1/documents/{doc.pk}/text/").status_code == 404
    assert bob.get(f"/api/v1/documents/{doc.pk}/pages/1/image/").status_code == 404
    assert bob.post(f"/api/v1/documents/{doc.pk}/retry/").status_code == 404


def test_import_queues_a_job(user):
    # D1 import path: every new document gets one queued job.
    doc = make_doc(user, invoice_pdf())
    assert doc.jobs.filter(status=JobStatus.QUEUED).count() == 1


def test_deleting_document_removes_pages_and_jobs(api, user):
    doc = make_doc(user, invoice_pdf())
    run_all()
    assert api.delete(f"/api/v1/documents/{doc.pk}/").status_code == 204
    assert OCRResult.objects.count() == 0 and ProcessingJob.objects.count() == 0
