"""
Auto-import: look in each connected Gmail for emails that are likely invoices, bills or
receipts and import their PDFs and scans, so the user does not tick each email by hand.

Read-only Gmail access only (the same gmail.readonly scope as Inbox Preview). It runs when
the user presses "Find invoices now", and every AUTO_IMPORT_EVERY_MINUTES in the worker for
users who switched it on. Email contents are never logged.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.email_connections import services as connection_services
from apps.email_connections.models import ConnectionStatus, EmailConnection
from apps.email_connections.providers.base import ProviderError
from apps.email_connections.token_manager import ConnectionUnavailable

from . import services
from .models import AutoImportSetting, CheckedEmail

logger = logging.getLogger(__name__)

WORDS = [
    "invoice",
    "bill",
    "receipt",
    "payment",
    "tax invoice",
    "gst",
    "gstin",
    "challan",
    "statement",
    "purchase order",
]
FILES = ["filename:pdf", "filename:jpg", "filename:jpeg", "filename:png", "filename:tif", "filename:tiff"]
MAX_EMAILS_PER_RUN = 25


def gmail_query(days_back: int) -> str:
    words = " OR ".join(f'"{w}"' if " " in w else w for w in WORDS)
    return f"has:attachment ({' OR '.join(FILES)}) ({words}) newer_than:{max(1, min(days_back, 365))}d -in:chats"


def get_setting(user) -> AutoImportSetting:
    setting, _ = AutoImportSetting.objects.get_or_create(user=user)
    return setting


def run_for_user(user, max_emails: int = MAX_EMAILS_PER_RUN) -> dict:
    """Check up to max_emails new emails across the user's connected Gmail accounts."""
    setting = get_setting(user)
    result = {"checked": 0, "imported": 0, "duplicates": 0, "skipped": 0, "error": ""}
    connections = EmailConnection.objects.filter(user=user, connection_status=ConnectionStatus.CONNECTED)
    if not connections.exists():
        result["error"] = "No connected Gmail account. Connect one on the Email Connections page."
    for connection in connections:
        if result["checked"] >= max_emails:
            break
        try:
            _run_connection(user, connection, setting.days_back, max_emails, result)
        except ConnectionUnavailable as exc:
            result["error"] = f"{connection.email_address}: {exc}"
        except ProviderError as exc:
            logger.warning("Auto-import Gmail error for connection %s: %s", connection.pk, type(exc).__name__)
            result["error"] = f"{connection.email_address}: Gmail did not answer. It will try again later."
    AutoImportSetting.objects.filter(pk=setting.pk).update(last_run_at=timezone.now(), last_result=result)
    logger.info("Auto-import for user %s: checked %s, imported %s", user.pk, result["checked"], result["imported"])
    return result


def _run_connection(user, connection, days_back, max_emails, result) -> None:
    seen = set(CheckedEmail.objects.filter(connection=connection).values_list("provider_message_id", flat=True))
    page_token = None
    for _ in range(4):  # at most 4 pages of 25 per run
        page = connection_services.list_messages(
            connection, page_size=25, page_token=page_token, query=gmail_query(days_back)
        )
        for message in page["results"]:
            if result["checked"] >= max_emails:
                return
            message_id = message["message_id"]
            if message_id in seen:
                continue
            outcome = services.import_from_email(user, connection, message_id, None, include_body=False).as_dict()
            with transaction.atomic():
                CheckedEmail.objects.get_or_create(user=user, connection=connection, provider_message_id=message_id)
            seen.add(message_id)
            result["checked"] += 1
            for key in ("imported", "duplicates", "skipped"):
                result[key] += outcome[key]
        page_token = page["next_page_token"]
        if not page_token:
            return


def run_due() -> int:
    """Worker: run auto-import for users who switched it on and are due. Returns users run."""
    every = timedelta(minutes=settings.AUTO_IMPORT_EVERY_MINUTES)
    due = AutoImportSetting.objects.filter(enabled=True).select_related("user")
    ran = 0
    for setting in due:
        if setting.last_run_at and setting.last_run_at > timezone.now() - every:
            continue
        try:
            run_for_user(setting.user)
        except Exception:  # one user's problem must not stop the worker
            logger.exception("Auto-import failed for user %s", setting.user_id)
            AutoImportSetting.objects.filter(pk=setting.pk).update(
                last_run_at=timezone.now(), last_result={"error": "Auto-import failed. It will try again later."}
            )
        ran += 1
    return ran
