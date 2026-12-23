"""
Import selected attachments (and optionally the email text) from Gmail.

The user picks an email in Inbox Preview, sees its attachments, and ticks the
ones to read. We fetch the message again on import (never trusting names or
sizes sent by the browser), download only the ticked parts, check that each
file really is a PDF or image, and store it encrypted. A file the user already
has (same SHA-256) is not stored again.
"""

import hashlib
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.email_connections import services as connection_services
from apps.email_connections.models import EmailConnection
from apps.email_connections.providers.gmail.client import AttachmentInfo, MessageDetail

from . import extraction as rules
from . import jobs, storage
from .models import (
    Document,
    DocumentStatus,
    EmailMessage,
    Extraction,
    FileKind,
    JobStatus,
    ProcessingJob,
    SourceFile,
)

logger = logging.getLogger(__name__)

MESSAGE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
BODY_PART = "body"
NOT_REAL_FILE = "The file is not a real PDF or image, so it was not saved."

PDF_EXT = (".pdf",)
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp")
IMAGE_MIME = ("image/jpeg", "image/jpg", "image/pjpeg", "image/png", "image/tiff", "image/webp")


def max_bytes() -> int:
    return settings.DOCUMENT_MAX_FILE_MB * 1024 * 1024


def expected_kind(filename: str, mime_type: str) -> str | None:
    """What the attachment claims to be, from its name and type. None = not supported."""
    name = filename.lower()
    mime = mime_type.lower()
    if mime == "application/pdf" or name.endswith(PDF_EXT):
        return FileKind.PDF
    if mime in IMAGE_MIME or name.endswith(IMAGE_EXT):
        return FileKind.IMAGE
    return None


def sniff(data: bytes) -> tuple[str, str] | None:
    """What the bytes really are: (kind, mime type), or None for anything else."""
    head = data[:16]
    if head.startswith(b"%PDF-") or b"%PDF-" in data[:1024]:
        return FileKind.PDF, "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return FileKind.IMAGE, "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return FileKind.IMAGE, "image/jpeg"
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return FileKind.IMAGE, "image/tiff"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return FileKind.IMAGE, "image/webp"
    return None


def unsupported_reason(att: AttachmentInfo) -> str:
    if expected_kind(att.filename, att.mime_type) is None:
        return "Only PDF and image files (JPG, PNG, TIFF, WEBP) can be read."
    if att.size > max_bytes():
        return f"File is larger than {settings.DOCUMENT_MAX_FILE_MB} MB."
    return ""


def get_connection(user, connection_id) -> EmailConnection | None:
    return EmailConnection.objects.filter(user=user, pk=connection_id).first()


def _fetch_message(connection: EmailConnection, message_id: str) -> MessageDetail:
    return connection_services.call_gmail(connection, lambda client: client.get_message(message_id))


def _imported_parts(user, connection, message_id: str) -> set[str]:
    return set(
        SourceFile.objects.filter(
            user=user, email_message__connection=connection, email_message__provider_message_id=message_id
        ).values_list("part_id", flat=True)
    )


def message_preview(user, connection: EmailConnection, message_id: str) -> dict:
    """Attachments and body of one email, with what can be read and what is already imported."""
    detail = _fetch_message(connection, message_id)
    imported = _imported_parts(user, connection, message_id)
    body = detail.body()
    s = detail.summary
    return {
        "message_id": s.message_id,
        "from": s.sender,
        "subject": s.subject,
        "received_at": s.received_at,
        "attachments": [
            {
                "part_id": a.part_id,
                "filename": a.filename,
                "mime_type": a.mime_type,
                "size": a.size,
                "supported": not unsupported_reason(a),
                "reason": unsupported_reason(a),
                "imported": a.part_id in imported,
            }
            for a in detail.attachments
        ],
        "body": {
            "available": body is not None,
            "mime_type": body.mime_type if body else "",
            "imported": BODY_PART in imported,
        },
    }


@dataclass
class ItemResult:
    part_id: str
    filename: str
    result: str  # imported | duplicate | skipped
    reason: str = ""
    document_id: str | None = None

    def as_dict(self):
        return self.__dict__.copy()


@dataclass
class ImportResult:
    items: list[ItemResult] = field(default_factory=list)

    @property
    def imported(self):
        return sum(1 for i in self.items if i.result == "imported")

    def as_dict(self):
        return {
            "imported": self.imported,
            "duplicates": sum(1 for i in self.items if i.result == "duplicate"),
            "skipped": sum(1 for i in self.items if i.result == "skipped"),
            "items": [i.as_dict() for i in self.items],
        }


def _parse_received(value: str | None):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _upsert_email(user, connection, detail: MessageDetail) -> EmailMessage:
    s = detail.summary
    email, _ = EmailMessage.objects.get_or_create(
        user=user,
        connection=connection,
        provider_message_id=s.message_id,
        defaults={
            "account_email": connection.email_address,
            "thread_id": s.thread_id[:64],
            "sender": s.sender[:500],
            "subject": s.subject[:500],
            "received_at": _parse_received(s.received_at),
        },
    )
    return email


def _store(user, email: EmailMessage, *, part_id, kind, filename, mime_type, data: bytes) -> ItemResult:
    digest = hashlib.sha256(data).hexdigest()
    existing = SourceFile.objects.filter(user=user, sha256=digest).select_related("document").first()
    if existing:
        return ItemResult(part_id, filename, "duplicate", "You already imported this file.", str(existing.document.pk))
    relative = storage.save(user.pk, data)
    try:
        with transaction.atomic():
            source = SourceFile.objects.create(
                user=user,
                email_message=email,
                part_id=part_id,
                kind=kind,
                filename=filename[:255],
                mime_type=mime_type[:100],
                size_bytes=len(data),
                sha256=digest,
                storage_path=relative,
            )
            document = Document.objects.create(user=user, source_file=source, status=DocumentStatus.WAITING)
            jobs.enqueue(document)
    except IntegrityError:
        # Same file imported at the same moment by another request.
        storage.delete(relative)
        existing = SourceFile.objects.filter(user=user, sha256=digest).select_related("document").first()
        return ItemResult(part_id, filename, "duplicate", "You already imported this file.", str(existing.document.pk))
    return ItemResult(part_id, filename, "imported", "", str(document.pk))


SMALL_IMAGE_BYTES = 30 * 1024  # logos and signature pictures, not invoices


def auto_parts(detail: MessageDetail) -> list[str]:
    """Attachments worth reading without asking: PDFs, and pictures big enough to be a scan."""
    return [
        a.part_id
        for a in detail.attachments
        if not unsupported_reason(a)
        and not (expected_kind(a.filename, a.mime_type) == FileKind.IMAGE and a.size < SMALL_IMAGE_BYTES)
    ]


def import_from_email(
    user, connection: EmailConnection, message_id: str, part_ids: list[str] | None, include_body: bool
) -> ImportResult:
    """part_ids=None: choose the attachments automatically (auto-import)."""
    detail = _fetch_message(connection, message_id)
    if part_ids is None:
        part_ids = auto_parts(detail)
        if not part_ids:
            return ImportResult()
    email = _upsert_email(user, connection, detail)
    by_part = {a.part_id: a for a in detail.attachments}
    result = ImportResult()

    for part_id in dict.fromkeys(part_ids):  # keep order, drop repeats
        att = by_part.get(part_id)
        if att is None:
            result.items.append(ItemResult(part_id, "", "skipped", "Attachment not found in this email."))
            continue
        reason = unsupported_reason(att)
        if reason:
            result.items.append(ItemResult(part_id, att.filename, "skipped", reason))
            continue
        if att.inline_data is not None:
            data = att.inline_data
        else:
            data = connection_services.call_gmail(
                connection, lambda client, a=att: client.get_attachment(message_id, a.attachment_id)
            )
        if len(data) > max_bytes():
            result.items.append(
                ItemResult(part_id, att.filename, "skipped", f"File is larger than {settings.DOCUMENT_MAX_FILE_MB} MB.")
            )
            continue
        real = sniff(data)
        if real is None:
            result.items.append(ItemResult(part_id, att.filename, "skipped", NOT_REAL_FILE))
            continue
        kind, mime = real
        result.items.append(
            _store(user, email, part_id=part_id, kind=kind, filename=att.filename, mime_type=mime, data=data)
        )

    if include_body:
        body = detail.body()
        if body is None or not body.content.strip():
            result.items.append(ItemResult(BODY_PART, "Email text", "skipped", "This email has no text to read."))
        else:
            ext = "html" if body.mime_type == "text/html" else "txt"
            result.items.append(
                _store(
                    user,
                    email,
                    part_id=BODY_PART,
                    kind=FileKind.EMAIL_BODY,
                    filename=f"email-text.{ext}",
                    mime_type=body.mime_type,
                    data=body.content,
                )
            )

    if not email.files.exists():
        email.delete()  # nothing was stored from it
    logger.info(
        "Import from message: user=%s connection=%s imported=%s total=%s",
        user.pk,
        connection.pk,
        result.imported,
        len(result.items),
    )
    return result


def delete_document(document: Document) -> None:
    email = document.source_file.email_message
    document.source_file.delete()  # cascades to the document; signal removes the file
    if not email.files.exists():
        email.delete()


STALE_AFTER = timedelta(minutes=2)


def can_retry(document: Document) -> bool:
    """Failed documents, and ones stuck on Waiting/Reading for a few minutes, can be read again."""
    if document.status == DocumentStatus.FAILED:
        return True
    if document.status in (DocumentStatus.WAITING, DocumentStatus.READING):
        return document.updated_at < timezone.now() - STALE_AFTER
    return False


def retry_document(document: Document) -> Document:
    """Read a document again from the start. Old unfinished jobs for it are cancelled."""
    with transaction.atomic():
        ProcessingJob.objects.filter(document=document, status__in=[JobStatus.QUEUED, JobStatus.RUNNING]).update(
            status=JobStatus.FAILED, error="Replaced by Read again.", worker="", finished_at=timezone.now()
        )
        Document.objects.filter(pk=document.pk).update(
            status=DocumentStatus.WAITING, error_message="", updated_at=timezone.now()
        )
        jobs.enqueue(document)
    document.refresh_from_db()
    return document


# --- D5 review --------------------------------------------------------------------------

REVIEWABLE = (DocumentStatus.NEEDS_REVIEW, DocumentStatus.APPROVED)


def save_review(document: Document, data: dict, approve: bool) -> Extraction:
    """Store the user's corrected values. approve=True marks the document as checked."""
    cleaned = rules.clean(data)
    with transaction.atomic():
        found = Extraction.objects.select_for_update().get(document=document)
        if cleaned != found.data:
            found.edited = True
        found.data = cleaned
        found.warnings = rules.checks(cleaned, document.country or None)
        jobs.mark_duplicate(found, document)
        found.approved_at = timezone.now() if approve else None
        found.save()
        Document.objects.filter(pk=document.pk).update(
            status=DocumentStatus.APPROVED if approve else DocumentStatus.NEEDS_REVIEW,
            document_type=rules.classify(cleaned, jobs.company_gstins(document.user_id)),
            updated_at=timezone.now(),
        )
    jobs.refresh_types(document.user_id)
    jobs.translate_items(document)  # L5: English for new or changed German descriptions (if switched on)
    found.refresh_from_db()
    return found


def set_country(document: Document, country: str) -> Extraction | None:
    """
    The user chooses the country (or clears it with ""). The values are read again with that
    country's number and date rules; values the user already corrected are kept.
    """
    Document.objects.filter(pk=document.pk).update(
        country=country,
        country_by_user=bool(country),
        country_confidence=1.0 if country else None,
        updated_at=timezone.now(),
    )
    document.refresh_from_db()
    jobs.extract_fields(document)
    return Extraction.objects.filter(document=document).first()


def approve_many(user, ids) -> int:
    """Approve the user's documents that need review, with no warnings and nothing marked unsure.
    Possible duplicates always have a warning, so they are never approved here."""
    docs = Document.objects.filter(
        user=user,
        pk__in=ids,
        status=DocumentStatus.NEEDS_REVIEW,
        extraction__warnings=[],
        extraction__uncertain={},
    )
    now = timezone.now()
    with transaction.atomic():
        ids = list(docs.values_list("pk", flat=True))
        Extraction.objects.filter(document_id__in=ids).update(approved_at=now)
        Document.objects.filter(pk__in=ids).update(status=DocumentStatus.APPROVED, updated_at=now)
    return len(ids)
