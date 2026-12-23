"""
Documents imported from email.

EmailMessage  one email the user chose to read (headers only, no body text here).
SourceFile    one attachment or email body taken from that email, stored encrypted
              on disk. The same file (same SHA-256) is stored only once per user.
Document      the file as it moves through reading: waiting -> reading ->
              needs review -> approved (or failed).

ProcessingJob one step of reading a document, run by `python manage.py run_worker`.
OCRResult     the text of one page with every word's position (from the PDF itself,
              the email HTML, or OCR in D3).

Later milestones add Transaction, TransactionLineItem and ExcelExport. Every row
belongs to exactly one user (directly or through its document).
"""

import uuid

from django.conf import settings
from django.db import models


class EmailMessage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_messages")
    # Kept if the connection row ever goes away, so imported documents are not lost.
    connection = models.ForeignKey(
        "email_connections.EmailConnection", on_delete=models.SET_NULL, null=True, related_name="email_messages"
    )
    account_email = models.EmailField(blank=True, default="")
    provider_message_id = models.CharField(max_length=64)
    thread_id = models.CharField(max_length=64, blank=True, default="")
    sender = models.CharField(max_length=500, blank=True, default="")
    subject = models.CharField(max_length=500, blank=True, default="")
    received_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "connection", "provider_message_id"], name="uniq_email_message_per_user_connection"
            )
        ]

    def __str__(self):
        return f"EmailMessage {self.provider_message_id}"


class FileKind(models.TextChoices):
    PDF = "pdf", "PDF"
    IMAGE = "image", "Image"
    EMAIL_BODY = "email_body", "Email text"


class SourceFile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="source_files")
    email_message = models.ForeignKey(EmailMessage, on_delete=models.CASCADE, related_name="files")
    # Gmail part id ("1", "2.1", ...). Stable for a message, unlike Gmail attachment ids.
    part_id = models.CharField(max_length=64)
    kind = models.CharField(max_length=20, choices=FileKind.choices)
    filename = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=100)
    size_bytes = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    # Path relative to DOCUMENT_STORAGE_DIR. The file there is Fernet-encrypted.
    storage_path = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "sha256"], name="uniq_source_file_per_user_sha256")]

    def __str__(self):
        return f"SourceFile {self.pk} ({self.kind})"


class DocumentStatus(models.TextChoices):
    WAITING = "waiting", "Waiting"
    READING = "reading", "Reading"
    TEXT_READY = "text_ready", "Text ready"
    NEEDS_REVIEW = "needs_review", "Needs review"
    APPROVED = "approved", "Approved"
    FAILED = "failed", "Failed"


class DocumentType(models.TextChoices):
    UNKNOWN = "unknown", "Not known yet"
    PURCHASE_INVOICE = "purchase_invoice", "Purchase invoice"
    SALES_INVOICE = "sales_invoice", "Sales invoice"
    INVOICE = "invoice", "Invoice"
    PAYMENT_RECEIPT = "payment_receipt", "Payment receipt"
    OTHER = "other", "Other"


class TextMethod(models.TextChoices):
    NONE = "", "Not read yet"
    PDF_TEXT = "pdf_text", "Text from the PDF"
    EMAIL_TEXT = "email_text", "Text from the email"
    OCR_NEEDED = "ocr_needed", "Scanned: needs OCR"
    OCR = "ocr", "OCR"


class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="documents")
    source_file = models.OneToOneField(SourceFile, on_delete=models.CASCADE, related_name="document")
    document_type = models.CharField(max_length=30, choices=DocumentType.choices, default=DocumentType.UNKNOWN)
    status = models.CharField(max_length=20, choices=DocumentStatus.choices, default=DocumentStatus.WAITING)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    text_method = models.CharField(max_length=20, choices=TextMethod.choices, blank=True, default="")
    error_message = models.CharField(max_length=500, blank=True, default="")
    # L3: language is only a hint (never used for the country). Country comes from evidence on
    # the invoice (tax IDs, currency, address); empty = not sure, the user chooses it.
    language = models.CharField(max_length=8, blank=True, default="")
    country = models.CharField(max_length=2, blank=True, default="")
    country_confidence = models.FloatField(null=True, blank=True)
    country_reasons = models.JSONField(default=list, blank=True)
    country_by_user = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "status"])]

    def __str__(self):
        return f"Document {self.pk} ({self.status})"


class JobStep(models.TextChoices):
    EXTRACT_TEXT = "extract_text", "Read text"
    OCR = "ocr", "OCR"
    LAYOUT = "layout", "Layout"
    EXTRACT_FIELDS = "extract_fields", "Find invoice values"


class JobStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    DONE = "done", "Done"
    FAILED = "failed", "Failed"


class ProcessingJob(models.Model):
    """A unit of background work. The worker claims jobs with SELECT ... FOR UPDATE SKIP LOCKED."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="jobs")
    step = models.CharField(max_length=30, choices=JobStep.choices)
    status = models.CharField(max_length=20, choices=JobStatus.choices, default=JobStatus.QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    run_after = models.DateTimeField()
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    worker = models.CharField(max_length=100, blank=True, default="")
    error = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["status", "run_after"])]

    def __str__(self):
        return f"Job {self.pk} {self.step} ({self.status})"


class OCRResult(models.Model):
    """
    Text of one page. `words` is a list of {"t": text, "b": [x0, y0, x1, y1], "c": confidence}
    with box coordinates as fractions (0 to 1) of the page width and height, top-left origin,
    so the frontend can draw them over a page image of any size.
    """

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="pages")
    page_number = models.PositiveIntegerField()
    method = models.CharField(max_length=20, choices=TextMethod.choices)
    width = models.FloatField(default=0)  # PDF points (1/72 inch) or pixels for images
    height = models.FloatField(default=0)
    text = models.TextField(blank=True, default="")
    words = models.JSONField(default=list, blank=True)
    # Lines, blocks, label/value pairs and tables (see reading/layout.py). Empty until analysed.
    layout = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["page_number"]
        constraints = [models.UniqueConstraint(fields=["document", "page_number"], name="uniq_page_per_document")]

    def __str__(self):
        return f"Page {self.page_number} of {self.document_id}"


class Extraction(models.Model):
    """
    Invoice / receipt values found in a document (see extraction.py), which the user
    checks and corrects before export. `machine_data` keeps what the rules found,
    `data` is what the user approved or edited, and what goes into Excel / CSV.
    """

    document = models.OneToOneField(Document, on_delete=models.CASCADE, related_name="extraction")
    data = models.JSONField(default=dict)
    machine_data = models.JSONField(default=dict)
    warnings = models.JSONField(default=list, blank=True)
    # OCR confidence (0-1) of machine-found values, e.g. {"total": 0.62}. Empty for exact text.
    confidence = models.JSONField(default=dict, blank=True)
    # L3: values that can be read more than one way, e.g. {"date": "03/04/2026 can be ..."} (marked yellow)
    uncertain = models.JSONField(default=dict, blank=True)
    # L3: as printed on the invoice, e.g. {"number": {"label": "Rechnungsnummer", "value": "RE-2026-0412"}}
    originals = models.JSONField(default=dict, blank=True)
    # L4: an older document of the same user with the same seller, number and total (only flagged)
    duplicate_of = models.ForeignKey(
        Document, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", db_index=True
    )
    # L5 (optional): machine translation of item descriptions, EXTRA to the originals:
    # {"engine": "...", "language": "de", "texts": {"Bremsbeläge (Satz)": "Brake linings (set)"}}
    translations = models.JSONField(default=dict, blank=True)
    version = models.PositiveSmallIntegerField(default=1)
    edited = models.BooleanField(default=False)  # the user changed something: re-reading keeps their values
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Extraction of {self.document_id}"


class AutoImportSetting(models.Model):
    """Per user: find invoice emails in Gmail and import their PDFs / scans without ticking each one."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="auto_import")
    enabled = models.BooleanField(default=False)
    days_back = models.PositiveSmallIntegerField(default=30)
    last_run_at = models.DateTimeField(null=True, blank=True)
    # {"checked": n, "imported": n, "duplicates": n, "skipped": n, "error": ""} of the last run
    last_result = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Auto-import for {self.user_id} ({'on' if self.enabled else 'off'})"


class CheckedEmail(models.Model):
    """An email auto-import already looked at, so it is not fetched again on every run."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="checked_emails")
    connection = models.ForeignKey(
        "email_connections.EmailConnection", on_delete=models.CASCADE, related_name="checked_emails"
    )
    provider_message_id = models.CharField(max_length=64)
    checked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["connection", "provider_message_id"], name="uniq_checked_email")]
