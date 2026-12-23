"""Easier use: auto-import of invoice emails, dashboard numbers, OCR confidence for the review form."""

import json
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from apps.documents import auto_import, dashboard, jobs
from apps.documents import extraction as ex
from apps.documents.models import AutoImportSetting, CheckedEmail, Document, Extraction
from apps.documents.reading.layout import analyse_words

from .test_extraction import import_samples
from .test_import import GMAIL, PDF, PNG, conn, full_message, mock_message, storage_dir  # noqa: F401
from .test_reading import api, fake_ocr, make_doc, run_all  # noqa: F401

pytestmark = pytest.mark.django_db
DATA = Path(__file__).parent / "data"


def mock_list(google, ids):
    google.add(responses.GET, GMAIL, json={"messages": [{"id": i} for i in ids], "resultSizeEstimate": len(ids)})


# --- Auto-import --------------------------------------------------------------------------


def test_query_looks_for_invoice_words_and_files():
    q = auto_import.gmail_query(30)
    assert "has:attachment" in q and "filename:pdf" in q and "invoice" in q and '"tax invoice"' in q
    assert "newer_than:30d" in q


def test_find_invoices_now_imports_pdfs_once(logged_in, conn, google):  # noqa: F811
    mock_list(google, ["m1"])
    mock_message(google)
    res = logged_in.post("/api/v1/documents/auto-import/run/")
    assert res.status_code == 200, res.content
    # The PDF is imported; the tiny PNG (a logo) and the .docx are not.
    assert res.json() | {"error": ""} == {"checked": 1, "imported": 1, "duplicates": 0, "skipped": 0, "error": ""}
    assert Document.objects.get().source_file.filename == "invoice-001.pdf"
    q = parse_qs(urlparse(next(c.request.url for c in google.calls if c.request.url.startswith(GMAIL + "?"))).query)
    assert "invoice" in q["q"][0]

    # Second press: the email was already checked, so it is not fetched again.
    mock_list(google, ["m1"])
    calls = len(google.calls)
    assert logged_in.post("/api/v1/documents/auto-import/run/").json()["checked"] == 0
    later = [c.request.url for c in google.calls[calls:]]
    assert not any("format=full" in u or "/attachments/" in u for u in later)
    assert CheckedEmail.objects.count() == 1


def test_big_scans_are_imported(logged_in, conn, google):  # noqa: F811
    big_png = PNG + b"\x00" * (40 * 1024)
    msg = full_message(attachments=[("2", "scan.png", "image/png", "att-png", len(big_png))])
    mock_list(google, ["m1"])
    mock_message(google, msg, files={"att-png": big_png})
    assert logged_in.post("/api/v1/documents/auto-import/run/").json()["imported"] == 1


def test_switch_and_settings(logged_in):
    body = logged_in.get("/api/v1/documents/auto-import/").json()
    assert body["enabled"] is False and body["days_back"] == 30
    res = logged_in.put("/api/v1/documents/auto-import/", {"enabled": True, "days_back": 7}, format="json")
    assert res.json()["enabled"] is True and res.json()["days_back"] == 7
    assert (
        logged_in.put("/api/v1/documents/auto-import/", {"enabled": True, "days_back": 0}, format="json").status_code
        == 400
    )


def test_no_connection_explains(logged_in):
    assert "Connect one" in logged_in.post("/api/v1/documents/auto-import/run/").json()["error"]


def test_worker_runs_only_switched_on_and_due(logged_in, conn, google, settings):  # noqa: F811
    from apps.accounts.models import User

    user = User.objects.get()
    AutoImportSetting.objects.create(user=user, enabled=False)
    assert auto_import.run_due() == 0
    AutoImportSetting.objects.filter(user=user).update(enabled=True)
    mock_list(google, [])
    assert auto_import.run_due() == 1
    assert auto_import.run_due() == 0  # not due again for AUTO_IMPORT_EVERY_MINUTES


# --- Dashboard ----------------------------------------------------------------------------


def test_dashboard_month_totals(api, user):  # noqa: F811
    import_samples(user)
    body = api.get("/api/v1/documents/dashboard/?month=2026-12").json()
    t = body["totals"]
    assert (t["purchases"], t["sales"], t["receipts"]) == (18366.0, 27140.0, 18366.0)
    assert (t["gst_paid"], t["gst_collected"], t["net_gst"]) == (2166.0, 4140.0, 1974.0)
    assert body["top_vendors"] == [{"name": "Sunrise Stationery Traders (SAMPLE)", "total": 18366.0}]
    assert body["status_counts"]["needs_review"] == 3
    assert body["months"][-1] == {"month": "2026-12", "purchases": 18366.0, "sales": 27140.0}
    assert len(body["months"]) == 6 and body["months"][0]["month"] == "2026-07"
    assert api.get("/api/v1/documents/dashboard/?month=2026-11").json()["totals"]["purchases"] == 0
    assert api.get("/api/v1/documents/dashboard/?month=2026-13").status_code == 400


def test_dashboard_is_per_user(user, other_user):
    import_samples(user)
    assert dashboard.build(other_user, date(2026, 12, 1))["totals"]["sales"] == 0


# --- OCR confidence ----------------------------------------------------------------------------


def test_confidence_marks_unsure_ocr_values():
    j = json.loads((DATA / "sample-scan-ocr-words.json").read_text())
    words = j["words"]
    for w in words:
        if w["t"] in ("6,077.00",):
            w["c"] = 0.41
        elif w["c"] >= 0.999:
            w["c"] = 0.98
    pages = [{"layout": analyse_words(words, j["width"], j["height"]), "words": words}]
    data = ex.extract(pages)
    conf = ex.confidence(pages, data)
    assert conf["total"] == 0.41 and conf["number"] >= 0.9


def test_confidence_empty_for_text_pdf(user):
    doc = import_samples(user)["sample-purchase-invoice.pdf"]
    assert Extraction.objects.get(document=doc).confidence == {}


def test_review_api_returns_confidence(api, user):  # noqa: F811
    doc = import_samples(user)["sample-purchase-invoice.pdf"]
    Extraction.objects.filter(document=doc).update(confidence={"total": 0.5})
    assert api.get(f"/api/v1/documents/{doc.pk}/extraction/").json()["confidence"] == {"total": 0.5}
    jobs.extract_fields(doc)  # a text PDF: re-reading sets it back to exact
    assert api.get(f"/api/v1/documents/{doc.pk}/extraction/").json()["confidence"] == {}
