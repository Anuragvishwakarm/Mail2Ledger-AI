"""
Read-only Gmail API access.

- list_messages: headers and Google's short snippet only (format=metadata).
- get_message: full structure of ONE message the user opened, to list its
  attachments and body parts (used only when the user chooses to import).
- get_attachment: download ONE attachment the user selected.

All calls are GET requests under the gmail.readonly scope. Nothing here logs
message content.
"""

import base64
import html
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime

import requests

from ..base import ProviderAuthError, ProviderError, ProviderTemporaryError

logger = logging.getLogger(__name__)

API = "https://gmail.googleapis.com/gmail/v1/users/me"
TIMEOUT = 15
MAX_PAGE_SIZE = 25
METADATA_HEADERS = ["From", "To", "Subject", "Date"]


class GmailRateLimited(ProviderTemporaryError):
    """Gmail quota hit (HTTP 429 or rateLimitExceeded)."""


class GmailScopeMissing(ProviderError):
    """The grant does not include gmail.readonly."""


class GmailUnauthorized(ProviderAuthError):
    """Access token rejected (HTTP 401)."""


@dataclass
class MessageSummary:
    message_id: str
    thread_id: str
    sender: str
    recipient: str
    subject: str
    received_at: str | None
    snippet: str
    is_unread: bool
    has_attachments: bool = False

    def as_dict(self):
        return {
            "message_id": self.message_id,
            "thread_id": self.thread_id,
            "from": self.sender,
            "to": self.recipient,
            "subject": self.subject,
            "received_at": self.received_at,
            "snippet": self.snippet,
            "is_unread": self.is_unread,
            "has_attachments": self.has_attachments,
        }


@dataclass
class MessagePage:
    messages: list[MessageSummary]
    next_page_token: str | None
    result_size_estimate: int


def _raise_for(res: requests.Response):
    if res.status_code < 400:
        return
    reason = ""
    try:
        err = res.json().get("error", {})
        reason = (err.get("errors") or [{}])[0].get("reason", "") or err.get("status", "")
    except ValueError:
        pass
    if res.status_code == 401:
        raise GmailUnauthorized("Gmail rejected the access token.")
    if res.status_code == 429 or reason in ("rateLimitExceeded", "userRateLimitExceeded"):
        raise GmailRateLimited("Gmail is busy (rate limit). Please wait a moment and try again.")
    if res.status_code == 403 and reason in (
        "insufficientPermissions",
        "PERMISSION_DENIED",
        "ACCESS_TOKEN_SCOPE_INSUFFICIENT",
    ):
        raise GmailScopeMissing("Gmail read permission was not granted for this account.")
    if res.status_code >= 500:
        raise ProviderTemporaryError(f"Gmail returned HTTP {res.status_code}.")
    raise ProviderError(f"Gmail request failed (HTTP {res.status_code}{', ' + reason if reason else ''}).")


class GmailClient:
    def __init__(self, access_token: str):
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {access_token}"

    def _get(self, path: str, params):
        try:
            res = self.session.get(f"{API}{path}", params=params, timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise ProviderTemporaryError("Could not reach Gmail.") from exc
        _raise_for(res)
        return res.json()

    def list_messages(self, page_size: int = 20, page_token: str | None = None, query: str = "") -> MessagePage:
        params = {"maxResults": max(1, min(page_size, MAX_PAGE_SIZE))}
        if page_token:
            params["pageToken"] = page_token
        if query:
            params["q"] = query
        data = self._get("/messages", params)
        ids = [m["id"] for m in data.get("messages", [])]
        with ThreadPoolExecutor(max_workers=5) as pool:
            messages = list(pool.map(self._get_metadata, ids))
        return MessagePage(
            messages=messages,
            next_page_token=data.get("nextPageToken"),
            result_size_estimate=int(data.get("resultSizeEstimate", 0)),
        )

    def _get_metadata(self, message_id: str) -> MessageSummary:
        params = [("format", "metadata"), *[("metadataHeaders", h) for h in METADATA_HEADERS]]
        data = self._get(f"/messages/{message_id}", params)
        return self._summary_from(data)

    @staticmethod
    def _summary_from(data: dict) -> MessageSummary:
        headers = {h["name"].lower(): h["value"] for h in data.get("payload", {}).get("headers", [])}
        internal = data.get("internalDate")
        received_at = (
            datetime.fromtimestamp(int(internal) / 1000, tz=UTC).isoformat().replace("+00:00", "Z")
            if internal
            else None
        )
        return MessageSummary(
            message_id=data["id"],
            thread_id=data.get("threadId", ""),
            sender=headers.get("from", ""),
            recipient=headers.get("to", ""),
            subject=headers.get("subject", ""),
            received_at=received_at,
            snippet=html.unescape(data.get("snippet", "")),
            is_unread="UNREAD" in data.get("labelIds", []),
            # multipart/mixed is how mail clients send files; good enough for a paperclip icon.
            has_attachments=data.get("payload", {}).get("mimeType", "") == "multipart/mixed",
        )

    def get_message(self, message_id: str) -> "MessageDetail":
        data = self._get(f"/messages/{message_id}", {"format": "full"})
        summary = self._summary_from(data)
        attachments: list[AttachmentInfo] = []
        bodies: dict[str, BodyPart] = {}
        _walk(data.get("payload", {}), attachments, bodies)
        return MessageDetail(summary=summary, attachments=attachments, bodies=bodies)

    def get_attachment(self, message_id: str, attachment_id: str) -> bytes:
        data = self._get(f"/messages/{message_id}/attachments/{attachment_id}", None)
        return decode_b64url(data.get("data", ""))


# --- Full message structure (only for a message the user chose to import) ---------------


@dataclass
class AttachmentInfo:
    part_id: str
    filename: str
    mime_type: str
    size: int
    attachment_id: str  # changes between fetches: always re-read before download
    inline_data: bytes | None = None  # small parts arrive inline instead of with an attachment id


@dataclass
class BodyPart:
    part_id: str
    mime_type: str  # text/plain or text/html
    content: bytes


@dataclass
class MessageDetail:
    summary: MessageSummary
    attachments: list[AttachmentInfo]
    bodies: dict[str, BodyPart]  # keyed by mime type, first one wins

    def body(self) -> BodyPart | None:
        """HTML keeps table structure, so it is preferred over plain text."""
        return self.bodies.get("text/html") or self.bodies.get("text/plain")


def decode_b64url(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)) if data else b""


def _walk(part: dict, attachments: list, bodies: dict) -> None:
    mime = (part.get("mimeType") or "").lower()
    body = part.get("body") or {}
    filename = part.get("filename") or ""
    if filename:
        inline = body.get("data")
        attachments.append(
            AttachmentInfo(
                part_id=part.get("partId", ""),
                filename=filename,
                mime_type=mime,
                size=int(body.get("size", 0)),
                attachment_id=body.get("attachmentId", ""),
                inline_data=decode_b64url(inline) if inline and not body.get("attachmentId") else None,
            )
        )
    elif mime in ("text/plain", "text/html") and mime not in bodies and body.get("data"):
        bodies[mime] = BodyPart(part_id=part.get("partId", ""), mime_type=mime, content=decode_b64url(body["data"]))
    for child in part.get("parts") or []:
        _walk(child, attachments, bodies)
