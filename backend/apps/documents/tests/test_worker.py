"""Worker robustness: stuck jobs left by an old or closed worker, unknown steps, Read again."""

from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.documents import jobs
from apps.documents.models import Document, DocumentStatus, JobStatus, ProcessingJob

from .factories import invoice_pdf
from .test_reading import api, fake_ocr, make_doc, run_all, storage_dir  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db

HOST = jobs.WORKER_NAME.split(":")[0]


def _stuck(doc, worker, started_minutes_ago=1, step="layout"):
    """What an old worker that died mid-job leaves behind."""
    ProcessingJob.objects.filter(document=doc).delete()
    job = ProcessingJob.objects.create(
        document=doc,
        step=step,
        status=JobStatus.RUNNING,
        attempts=1,
        worker=worker,
        started_at=timezone.now() - timedelta(minutes=started_minutes_ago),
        run_after=timezone.now(),
    )
    Document.objects.filter(pk=doc.pk).update(status=DocumentStatus.READING)
    return job


def test_start_puts_back_job_from_closed_worker_on_same_pc(user):
    doc = make_doc(user, invoice_pdf())
    run_all()
    job = _stuck(doc, f"{HOST}:99999")
    assert jobs.recover_on_start() == (1, 1)
    job.refresh_from_db()
    doc.refresh_from_db()
    assert job.status == JobStatus.QUEUED and job.worker == ""
    assert doc.status == DocumentStatus.NEEDS_REVIEW  # it has values already, so not left on Reading
    run_all()
    job.refresh_from_db()
    assert job.status == JobStatus.DONE


def test_start_leaves_fresh_job_of_another_pc_alone(user):
    doc = make_doc(user, invoice_pdf())
    job = _stuck(doc, "other-pc:1")
    assert jobs.recover_on_start() == (0, 0)
    job.refresh_from_db()
    assert job.status == JobStatus.RUNNING


def test_start_recovers_old_job_of_another_pc(user):
    doc = make_doc(user, invoice_pdf())
    job = _stuck(doc, "other-pc:1", started_minutes_ago=60)
    assert jobs.recover_on_start() == (1, 1)
    job.refresh_from_db()
    doc.refresh_from_db()
    assert job.status == JobStatus.QUEUED and doc.status == DocumentStatus.WAITING


def test_unknown_step_does_not_crash_or_stick(user):
    doc = make_doc(user, invoice_pdf())
    run_all()
    ProcessingJob.objects.create(document=doc, step="from_newer_version", run_after=timezone.now())
    assert jobs.process_next()
    doc.refresh_from_db()
    job = doc.jobs.get(step="from_newer_version")
    assert doc.status == DocumentStatus.NEEDS_REVIEW
    assert job.status == JobStatus.QUEUED and job.run_after > timezone.now()


def test_run_worker_once_repairs_and_reads(user):
    doc = make_doc(user, invoice_pdf())
    _stuck(doc, f"{HOST}:99999", step="extract_text")
    out = StringIO()
    call_command("run_worker", "--once", stdout=out)
    assert "fixed 1 document" in out.getvalue()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW


def test_read_again_for_stuck_document(api, user):  # noqa: F811
    doc = make_doc(user, invoice_pdf())
    old = _stuck(doc, "other-pc:1")
    body = api.get(f"/api/v1/documents/{doc.pk}/").json()
    assert body["can_retry"] is False
    assert api.post(f"/api/v1/documents/{doc.pk}/retry/").status_code == 409  # just started: give it time

    Document.objects.filter(pk=doc.pk).update(updated_at=timezone.now() - timedelta(minutes=5))
    body = api.get(f"/api/v1/documents/{doc.pk}/").json()
    assert body["can_retry"] is True and "Read again" in body["note"]
    assert api.post(f"/api/v1/documents/{doc.pk}/retry/").json()["status"] == "waiting"
    old.refresh_from_db()
    assert old.status == JobStatus.FAILED
    run_all()
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_REVIEW


def test_worker_check_runs(user):
    doc = make_doc(user, invoice_pdf())
    _stuck(doc, "")
    ProcessingJob.objects.filter(document=doc).update(status=JobStatus.QUEUED)
    out = StringIO()
    call_command("worker_check", stdout=out)
    text = out.getvalue()
    assert "Database connection" in text and "show Reading but no worker" in text
