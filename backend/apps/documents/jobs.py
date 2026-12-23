"""
A small database-backed job queue (no Redis or Celery needed on a PC).

- enqueue() adds a job when a document is imported or retried.
- claim_next() takes one job with SELECT ... FOR UPDATE SKIP LOCKED, so several
  workers can run at once without taking the same job.
- run_job() runs the step. A ReadError (bad file) fails at once with a clear
  message; any other error is retried with a growing delay, up to max_attempts.
- recover_stuck() puts back jobs left "running" by a worker that was closed.

Logs hold only ids, steps and timings: never file names or document text.
"""

import logging
import os
import socket
import time
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from common.crypto import DecryptionError

from . import duplicates, storage, translation
from . import extraction as rules
from .models import (
    Document,
    DocumentStatus,
    Extraction,
    FileKind,
    JobStatus,
    JobStep,
    OCRResult,
    ProcessingJob,
    TextMethod,
)
from .reading import PageText, ReadError
from .reading.email_text import read_email
from .reading.layout import analyse_text, analyse_words
from .reading.ocr import read_with_ocr
from .reading.pdf_text import read_pdf
from .reading.render import image_size

logger = logging.getLogger(__name__)

STUCK_AFTER = timedelta(minutes=15)
WORKER_NAME = f"{socket.gethostname()}:{os.getpid()}"
GENERIC_ERROR = "Something went wrong while reading this document. Press Retry to try again."


def enqueue(document: Document, step: str = JobStep.EXTRACT_TEXT) -> ProcessingJob:
    return ProcessingJob.objects.create(document=document, step=step, run_after=timezone.now())


def recover_stuck() -> int:
    cutoff = timezone.now() - STUCK_AFTER
    return ProcessingJob.objects.filter(status=JobStatus.RUNNING, started_at__lt=cutoff).update(
        status=JobStatus.QUEUED, worker=""
    )


def recover_on_start() -> tuple[int, int]:
    """
    Run when a worker starts. Jobs left "running" by an earlier worker on this computer
    (closed window, crash, or an older version of the app) go back in the queue, and
    documents shown as "Reading" with nothing actually running get their real status back.
    Returns (jobs put back, documents fixed).
    """
    host = WORKER_NAME.split(":")[0]
    jobs_back = (
        ProcessingJob.objects.filter(status=JobStatus.RUNNING)
        .filter(Q(worker__startswith=f"{host}:") | Q(worker="") | Q(started_at__lt=timezone.now() - STUCK_AFTER))
        .exclude(worker=WORKER_NAME)
        .update(status=JobStatus.QUEUED, worker="", run_after=timezone.now())
    )
    docs_fixed = 0
    for doc in Document.objects.filter(status=DocumentStatus.READING).exclude(jobs__status=JobStatus.RUNNING):
        settle_status(doc.pk)
        docs_fixed += 1
    return jobs_back, docs_fixed


def settle_status(document_id) -> None:
    """Status when nothing is running: from what we already have (values, text, or nothing yet)."""
    found = Extraction.objects.filter(document_id=document_id).first()
    if found is not None:
        status = DocumentStatus.APPROVED if found.approved_at else DocumentStatus.NEEDS_REVIEW
    elif OCRResult.objects.filter(document_id=document_id).exclude(method=TextMethod.OCR_NEEDED).exists():
        status = DocumentStatus.TEXT_READY
    else:
        status = DocumentStatus.WAITING
    Document.objects.filter(pk=document_id).exclude(status=DocumentStatus.FAILED).update(
        status=status, updated_at=timezone.now()
    )


def claim_next() -> ProcessingJob | None:
    with transaction.atomic():
        job = (
            ProcessingJob.objects.select_for_update(skip_locked=True)
            .filter(status=JobStatus.QUEUED, run_after__lte=timezone.now())
            .order_by("run_after", "created_at")
            .first()
        )
        if job is None:
            return None
        job.status = JobStatus.RUNNING
        job.attempts += 1
        job.started_at = timezone.now()
        job.worker = WORKER_NAME
        job.save(update_fields=["status", "attempts", "started_at", "worker"])
        Document.objects.filter(pk=job.document_id).update(
            status=DocumentStatus.READING, error_message="", updated_at=timezone.now()
        )
    return job


def run_job(job: ProcessingJob) -> None:
    started = time.monotonic()
    handler = HANDLERS.get(job.step)
    if handler is None:  # a job made by a newer version of the app
        _finish(job, started, JobStatus.QUEUED, "")
        ProcessingJob.objects.filter(pk=job.pk).update(
            status=JobStatus.QUEUED, worker="", run_after=timezone.now() + timedelta(minutes=5)
        )
        settle_status(job.document_id)
        logger.warning("Job %s has unknown step %r: this worker is out of date, restart it.", job.pk, job.step)
        return
    try:
        handler(job.document)
    except ReadError as exc:
        _finish(job, started, JobStatus.FAILED, str(exc))
        _fail_document(job.document_id, str(exc))
        logger.info("Job %s (%s) failed: unreadable document %s", job.pk, job.step, job.document_id)
        return
    except Exception:
        logger.exception("Job %s (%s) error on attempt %s", job.pk, job.step, job.attempts)
        if job.attempts < job.max_attempts:
            delay = 30 * (2 ** (job.attempts - 1))  # 30 s, 60 s, ...
            ProcessingJob.objects.filter(pk=job.pk).update(
                status=JobStatus.QUEUED,
                run_after=timezone.now() + timedelta(seconds=delay),
                error="Temporary error, will retry.",
                worker="",
            )
            settle_status(job.document_id)
        else:
            _finish(job, started, JobStatus.FAILED, GENERIC_ERROR)
            _fail_document(job.document_id, GENERIC_ERROR)
        return
    _finish(job, started, JobStatus.DONE, "")
    if Document.objects.filter(pk=job.document_id, status=DocumentStatus.READING).exists():
        settle_status(job.document_id)  # a step that does not set a status itself
    logger.info("Job %s (%s) done in %s ms", job.pk, job.step, int((time.monotonic() - started) * 1000))


def process_next() -> bool:
    """Run one job if there is one. Returns True if a job ran."""
    job = claim_next()
    if job is None:
        return False
    run_job(job)
    return True


def _finish(job, started, status, error):
    ProcessingJob.objects.filter(pk=job.pk).update(
        status=status,
        finished_at=timezone.now(),
        duration_ms=int((time.monotonic() - started) * 1000),
        error=error[:500],
    )


def _fail_document(document_id, message):
    Document.objects.filter(pk=document_id).update(
        status=DocumentStatus.FAILED, error_message=message[:500], updated_at=timezone.now()
    )


# --- Steps -----------------------------------------------------------------------------


def extract_text(document: Document) -> None:
    source = document.source_file
    data = _read_file(source)

    if source.kind == FileKind.PDF:
        pages, page_count, has_text = read_pdf(data, settings.DOCUMENT_MAX_PAGES)
        method = TextMethod.PDF_TEXT if has_text else TextMethod.OCR_NEEDED
    elif source.kind == FileKind.EMAIL_BODY:
        pages, page_count, method = [read_email(data, source.mime_type)], 1, TextMethod.EMAIL_TEXT
        if not pages[0].text.strip():
            raise ReadError("This email has no text to read.")
    elif source.kind == FileKind.IMAGE:
        w, h = image_size(data)
        pages, page_count, method = [PageText(1, float(w), float(h), "", [])], 1, TextMethod.OCR_NEEDED
    else:
        raise ReadError("This file type cannot be read.")

    _save_pages(document, pages, method, page_count)
    if method == TextMethod.OCR_NEEDED:
        enqueue(document, JobStep.OCR)
    else:
        extract_fields(document)


def ocr(document: Document) -> None:
    source = document.source_file
    data = _read_file(source)
    pages = read_with_ocr(data, source.kind, settings.DOCUMENT_MAX_PAGES)
    _save_pages(document, pages, TextMethod.OCR, len(pages))
    extract_fields(document)


def layout(document: Document) -> None:
    """(Re)build the layout of pages already read, e.g. after an update of the layout rules."""
    for page in document.pages.all():
        page.layout = page_layout(page.method, page.text, page.words, page.width, page.height)
        page.save(update_fields=["layout"])
    if document.pages.exclude(method=TextMethod.OCR_NEEDED).exists():
        extract_fields(document)


def _pages_for_rules(document: Document) -> list[dict]:
    return [
        {"page_number": p.page_number, "layout": p.layout, "text": p.text, "words": p.words}
        for p in document.pages.exclude(method=TextMethod.OCR_NEEDED)
    ]


def _about_fields(about: dict, document: Document) -> dict:
    """Language and country to save on the document. A country the user chose is kept."""
    out = {"language": about["language"] or ""}
    if not document.country_by_user:
        out |= {
            "country": about["country"] or "",
            "country_confidence": about["country_confidence"],
            "country_reasons": about["country_reasons"],
        }
    return out


def extract_fields(document: Document) -> None:
    """Find the invoice / receipt values (D5, L3). Values the user already corrected are kept."""
    pages = _pages_for_rules(document)
    if not pages:
        return
    chosen = document.country if document.country_by_user and document.country else None
    found, about = rules.extract_all(pages, country=chosen)
    with transaction.atomic():
        current = Extraction.objects.select_for_update().filter(document=document).first()
        if current is None:
            current = Extraction(document=document)
        current.machine_data = found
        current.confidence = rules.confidence(pages, found, about["decimal_mark"])
        current.uncertain = about["uncertain"]
        current.originals = about["originals"]
        current.version = rules.EXTRACTION_VERSION
        if not current.edited:
            current.data = found
            current.approved_at = None
        current.warnings = rules.checks(current.data, chosen or about["country"])
        mark_duplicate(current, document)
        current.save()
        doc_type = rules.classify(current.data, company_gstins(document.user_id))
        Document.objects.filter(pk=document.pk).update(
            status=DocumentStatus.APPROVED if current.approved_at else DocumentStatus.NEEDS_REVIEW,
            document_type=doc_type,
            error_message="",
            updated_at=timezone.now(),
            **_about_fields(about, document),
        )
    refresh_types(document.user_id)
    translate_items(document)


def translate_items(document: Document) -> None:
    """L5 (optional): English text for German item descriptions, kept beside the originals."""
    language = Document.objects.filter(pk=document.pk).values_list("language", flat=True).first() or ""
    found = Extraction.objects.filter(document=document).first()
    if found is None or language not in translation.LANGUAGES:
        return
    descriptions = [i.get("description") for i in found.data.get("line_items") or []]
    known = (found.translations or {}).get("texts", {}) if found.translations.get("language") == language else {}
    new = translation.translate([d for d in descriptions if d and d.strip() not in known], language)
    if not new:
        return
    texts = {k: v for k, v in {**known, **new}.items() if k in {(d or "").strip() for d in descriptions}}
    Extraction.objects.filter(pk=found.pk).update(
        translations={"engine": translation.ENGINE, "language": language, "texts": texts}
    )


def mark_duplicate(found: Extraction, document: Document) -> None:
    """L4: flag (never merge or delete) the same transaction already read from another file."""
    original = duplicates.find_duplicate(document, found.data)
    found.duplicate_of = original
    if original is not None:
        found.warnings = [*found.warnings, duplicates.warning(original)]


def describe_existing(document: Document) -> bool:
    """
    For documents read before L3: save language, country, original labels and yellow marks.
    The values, the user's corrections and approvals are NOT changed. -> True if updated.
    """
    current = Extraction.objects.filter(document=document).first()
    pages = _pages_for_rules(document)
    if current is None or not pages:
        return False
    chosen = document.country if document.country_by_user and document.country else None
    found, about = rules.extract_all(pages, country=chosen)
    uncertain = {k: v for k, v in about["uncertain"].items() if k == "country" or current.data.get(k) == found.get(k)}
    current.warnings = rules.checks(current.data, document.country or about["country"])
    mark_duplicate(current, document)  # L4: tax ID checks and duplicates; values are not changed
    Extraction.objects.filter(pk=current.pk).update(
        uncertain=uncertain,
        originals=about["originals"],
        warnings=current.warnings,
        duplicate_of=current.duplicate_of,
    )
    Document.objects.filter(pk=document.pk).update(**_about_fields(about, document))
    translate_items(document)  # L5: extra English text only, if translation is switched on
    return True


def company_gstins(user_id) -> set[str]:
    """
    The user's own GSTIN: the one that shows up in the most of their documents (at least 2).
    It is the buyer on purchase invoices and the seller on sales invoices.
    """
    counts: dict[str, int] = {}
    for data in Extraction.objects.filter(document__user_id=user_id).values_list("data", flat=True):
        for g in {data.get("seller_gstin"), data.get("buyer_gstin")} - {None, ""}:
            counts[g] = counts.get(g, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])
    if not ranked or ranked[0][1] < 2 or (len(ranked) > 1 and ranked[1][1] == ranked[0][1]):
        return set()
    return {ranked[0][0]}


def refresh_types(user_id) -> None:
    """Purchase or sales can change once we know the user's GSTIN, so update the others too."""
    mine = company_gstins(user_id)
    for doc_id, data, current in Document.objects.filter(user_id=user_id, extraction__isnull=False).values_list(
        "pk", "extraction__data", "document_type"
    ):
        new = rules.classify(data or {}, mine)
        if new != current:
            Document.objects.filter(pk=doc_id).update(document_type=new)


def page_layout(method, text, words, width, height) -> dict:
    if method == TextMethod.OCR_NEEDED:
        return {}
    if method == TextMethod.EMAIL_TEXT or not words:
        return analyse_text(text)
    return analyse_words(words, width, height)


def _read_file(source) -> bytes:
    try:
        return storage.read(source.storage_path)
    except (storage.StorageError, DecryptionError) as exc:
        raise ReadError("The saved file could not be opened. Delete it and import it again.") from exc


def _save_pages(document, pages, method, page_count) -> None:
    with transaction.atomic():
        OCRResult.objects.filter(document=document).delete()
        OCRResult.objects.bulk_create(
            OCRResult(
                document=document,
                page_number=p.page_number,
                method=method,
                width=p.width,
                height=p.height,
                text=p.text,
                words=[w.as_json() for w in p.words],
                layout=page_layout(method, p.text, [w.as_json() for w in p.words], p.width, p.height),
            )
            for p in pages
        )
        # Scans stay "Waiting" until their OCR job runs; everything else has its text now.
        status = DocumentStatus.WAITING if method == TextMethod.OCR_NEEDED else DocumentStatus.TEXT_READY
        Document.objects.filter(pk=document.pk).update(
            status=status, text_method=method, page_count=page_count, error_message="", updated_at=timezone.now()
        )


HANDLERS = {
    JobStep.EXTRACT_TEXT: extract_text,
    JobStep.OCR: ocr,
    JobStep.LAYOUT: layout,
    JobStep.EXTRACT_FIELDS: extract_fields,
}
