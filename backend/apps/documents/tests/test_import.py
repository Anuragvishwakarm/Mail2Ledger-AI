"""
D1: choose attachments in an email and import them (encrypted, no duplicates).

Gmail is mocked with `responses`; all files are tiny synthetic samples made here,
never real customer data.
"""

import base64
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from apps.documents.models import Document, EmailMessage, SourceFile
from apps.email_connections.models import ConnectionStatus, EmailConnection
from apps.email_connections.providers.gmail import scopes
from apps.email_connections.tests.conftest import connect_account

pytestmark = pytest.mark.django_db

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
READ_SCOPE_STR = " ".join(scopes.READ_SCOPES)

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
FAKE_PDF = b"MZ\x90\x00 this is really a program"
HTML = b"<html><body><table><tr><td>Invoice No</td><td>INV-001</td></tr></table></body></html>"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


@pytest.fixture(autouse=True)
def storage_dir(settings, tmp_path):
    settings.DOCUMENT_STORAGE_DIR = tmp_path / "documents"
    settings.GMAIL_READ_ENABLED = True
    return settings.DOCUMENT_STORAGE_DIR


@pytest.fixture
def conn(logged_in, google):
    connect_account(logged_in, google, scope=READ_SCOPE_STR)
    return EmailConnection.objects.get()


def full_message(msg_id="m1", attachments=None, html=HTML):
    """A Gmail format=full message: multipart/mixed with an HTML body and attachments."""
    attachments = (
        attachments
        if attachments is not None
        else [
            ("2", "invoice-001.pdf", "application/pdf", "att-pdf", len(PDF)),
            ("3", "photo.png", "image/png", "att-png", len(PNG)),
            (
                "4",
                "notes.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "att-doc",
                900,
            ),
        ]
    )
    parts = [
        {
            "partId": "0",
            "mimeType": "multipart/alternative",
            "filename": "",
            "body": {"size": 0},
            "parts": [
                {
                    "partId": "0.0",
                    "mimeType": "text/plain",
                    "filename": "",
                    "body": {"size": 10, "data": b64(b"Invoice")},
                },
                {
                    "partId": "0.1",
                    "mimeType": "text/html",
                    "filename": "",
                    "body": {"size": len(html), "data": b64(html)},
                },
            ],
        }
    ]
    for part_id, name, mime, att_id, size in attachments:
        parts.append(
            {"partId": part_id, "mimeType": mime, "filename": name, "body": {"attachmentId": att_id, "size": size}}
        )
    return {
        "id": msg_id,
        "threadId": "t1",
        "labelIds": ["INBOX"],
        "snippet": "Please find the invoice",
        "internalDate": "1765180800000",
        "payload": {
            "mimeType": "multipart/mixed",
            "headers": [
                {"name": "From", "value": "Vendor <billing@vendor.example>"},
                {"name": "Subject", "value": "Invoice INV-001"},
            ],
            "parts": parts,
        },
    }


def mock_message(google, msg=None, files=None):
    msg = msg or full_message()
    google.add(responses.GET, f"{GMAIL}/{msg['id']}", json=msg)
    files = files if files is not None else {"att-pdf": PDF, "att-png": PNG}
    for att_id, data in files.items():
        google.add(
            responses.GET, f"{GMAIL}/{msg['id']}/attachments/{att_id}", json={"size": len(data), "data": b64(data)}
        )


def do_import(client, conn, part_ids=("2",), include_body=False, message_id="m1"):
    return client.post(
        "/api/v1/documents/import/",
        {
            "connection_id": str(conn.pk),
            "message_id": message_id,
            "part_ids": list(part_ids),
            "include_body": include_body,
        },
        format="json",
    )


# --- Preview -----------------------------------------------------------------------


def test_preview_lists_attachments_with_supported_flags(logged_in, conn, google):
    mock_message(google)
    res = logged_in.get("/api/v1/documents/email-message/", {"connection_id": str(conn.pk), "message_id": "m1"})
    assert res.status_code == 200, res.content
    data = res.json()
    assert data["subject"] == "Invoice INV-001"
    by_name = {a["filename"]: a for a in data["attachments"]}
    assert by_name["invoice-001.pdf"]["supported"] is True
    assert by_name["photo.png"]["supported"] is True
    assert by_name["notes.docx"]["supported"] is False and "PDF" in by_name["notes.docx"]["reason"]
    assert data["body"] == {"available": True, "mime_type": "text/html", "imported": False}
    # Only the message itself was fetched, never an attachment.
    assert not any("/attachments/" in c.request.url for c in google.calls)


def test_preview_marks_imported_parts(logged_in, conn, google):
    mock_message(google)
    assert do_import(logged_in, conn, ["2"]).status_code == 200
    res = logged_in.get("/api/v1/documents/email-message/", {"connection_id": str(conn.pk), "message_id": "m1"})
    flags = {a["part_id"]: a["imported"] for a in res.json()["attachments"]}
    assert flags == {"2": True, "3": False, "4": False}


def test_preview_rejects_bad_message_id(logged_in, conn):
    res = logged_in.get("/api/v1/documents/email-message/", {"connection_id": str(conn.pk), "message_id": "../x"})
    assert res.status_code == 400


def test_large_attachment_is_not_supported(logged_in, conn, google, settings):
    settings.DOCUMENT_MAX_FILE_MB = 1
    msg = full_message(attachments=[("2", "big.pdf", "application/pdf", "att-big", 2 * 1024 * 1024)])
    mock_message(google, msg, files={})
    res = logged_in.get("/api/v1/documents/email-message/", {"connection_id": str(conn.pk), "message_id": "m1"})
    att = res.json()["attachments"][0]
    assert att["supported"] is False and "1 MB" in att["reason"]


# --- Import ------------------------------------------------------------------------


def test_import_saves_encrypted_files_and_documents(logged_in, conn, google, storage_dir):
    mock_message(google)
    res = do_import(logged_in, conn, ["2", "3"], include_body=True)
    assert res.status_code == 200, res.content
    data = res.json()
    assert data["imported"] == 3 and data["skipped"] == 0 and data["duplicates"] == 0

    assert EmailMessage.objects.count() == 1
    email = EmailMessage.objects.get()
    assert email.sender == "Vendor <billing@vendor.example>" and email.subject == "Invoice INV-001"
    kinds = sorted(SourceFile.objects.values_list("kind", flat=True))
    assert kinds == ["email_body", "image", "pdf"]
    assert set(Document.objects.values_list("status", flat=True)) == {"waiting"}

    pdf = SourceFile.objects.get(kind="pdf")
    on_disk = (Path(storage_dir) / pdf.storage_path).read_bytes()
    assert b"%PDF" not in on_disk  # encrypted at rest
    assert pdf.filename == "invoice-001.pdf" and pdf.mime_type == "application/pdf"
    assert pdf.storage_path.startswith(f"{pdf.user_id}/") and "invoice" not in pdf.storage_path

    body = SourceFile.objects.get(kind="email_body")
    assert body.filename == "email-text.html" and body.part_id == "body"


def test_download_returns_original_bytes(logged_in, conn, google):
    mock_message(google)
    doc_id = do_import(logged_in, conn, ["2"]).json()["items"][0]["document_id"]
    res = logged_in.get(f"/api/v1/documents/{doc_id}/file/")
    assert res.status_code == 200
    assert res.content == PDF
    assert res["Content-Disposition"] == 'attachment; filename="invoice-001.pdf"'
    assert res["X-Content-Type-Options"] == "nosniff"


def test_same_file_is_never_stored_twice(logged_in, conn, google, storage_dir):
    mock_message(google)
    first = do_import(logged_in, conn, ["2"]).json()
    # The same PDF arrives again in a different email.
    msg2 = full_message("m2", attachments=[("2", "copy.pdf", "application/pdf", "att-pdf", len(PDF))])
    mock_message(google, msg2, files={"att-pdf": PDF})
    second = do_import(logged_in, conn, ["2"], message_id="m2").json()
    assert second["duplicates"] == 1 and second["imported"] == 0
    assert second["items"][0]["document_id"] == first["items"][0]["document_id"]
    assert SourceFile.objects.count() == 1
    assert len(list(Path(storage_dir).rglob("*.bin"))) == 1
    assert EmailMessage.objects.count() == 1  # nothing kept from the second email


def test_file_that_is_not_really_a_pdf_is_skipped(logged_in, conn, google):
    mock_message(google, files={"att-pdf": FAKE_PDF, "att-png": PNG})
    res = do_import(logged_in, conn, ["2"]).json()
    assert res["skipped"] == 1 and "not a real PDF" in res["items"][0]["reason"]
    assert SourceFile.objects.count() == 0 and EmailMessage.objects.count() == 0


def test_unsupported_and_unknown_parts_are_skipped(logged_in, conn, google):
    mock_message(google)
    res = do_import(logged_in, conn, ["4", "9"]).json()
    reasons = [i["reason"] for i in res["items"]]
    assert res["skipped"] == 2
    assert "Only PDF and image" in reasons[0] and "not found" in reasons[1]
    assert not any("/attachments/" in c.request.url for c in google.calls)


def test_inline_attachment_data_is_used_without_extra_download(logged_in, conn, google):
    msg = full_message(attachments=[])
    msg["payload"]["parts"].append(
        {"partId": "2", "mimeType": "image/png", "filename": "logo.png", "body": {"size": len(PNG), "data": b64(PNG)}}
    )
    mock_message(google, msg, files={})
    res = do_import(logged_in, conn, ["2"]).json()
    assert res["imported"] == 1


def test_import_needs_something_selected(logged_in, conn):
    res = do_import(logged_in, conn, [], include_body=False)
    assert res.status_code == 400


def test_import_rejects_bad_part_id(logged_in, conn):
    res = do_import(logged_in, conn, ["../../etc"])
    assert res.status_code == 400


def test_import_from_disconnected_account_is_refused(logged_in, conn):
    EmailConnection.objects.filter(pk=conn.pk).update(connection_status=ConnectionStatus.DISCONNECTED)
    res = do_import(logged_in, conn, ["2"])
    assert res.status_code == 409


def test_import_without_read_scope_asks_to_reconnect(logged_in, google, settings):
    settings.GMAIL_READ_ENABLED = False
    connect_account(logged_in, google)  # identity scopes only, connected before read access existed
    settings.GMAIL_READ_ENABLED = True
    conn = EmailConnection.objects.get()
    res = do_import(logged_in, conn, ["2"])
    assert res.status_code == 409 and res.json()["error"]["code"] == "authorization_required"


# --- Isolation and delete ----------------------------------------------------------


def test_other_user_cannot_see_or_use_my_documents(logged_in, conn, google, other_user, client):
    mock_message(google)
    doc_id = do_import(logged_in, conn, ["2"]).json()["items"][0]["document_id"]

    from rest_framework.test import APIClient

    bob = APIClient()
    bob.force_authenticate(other_user)
    assert bob.get("/api/v1/documents/").json()["count"] == 0
    assert bob.get(f"/api/v1/documents/{doc_id}/").status_code == 404
    assert bob.get(f"/api/v1/documents/{doc_id}/file/").status_code == 404
    assert bob.delete(f"/api/v1/documents/{doc_id}/").status_code == 404
    # Bob cannot import through Alice's connection either.
    res = bob.post(
        "/api/v1/documents/import/",
        {"connection_id": str(conn.pk), "message_id": "m1", "part_ids": ["2"]},
        format="json",
    )
    assert res.status_code == 404
    res = bob.get("/api/v1/documents/email-message/", {"connection_id": str(conn.pk), "message_id": "m1"})
    assert res.status_code == 404


def test_list_and_filter_documents(logged_in, conn, google):
    mock_message(google)
    do_import(logged_in, conn, ["2", "3"], include_body=True)
    data = logged_in.get("/api/v1/documents/").json()
    assert data["count"] == 3
    item = data["results"][0]
    assert {"id", "status", "status_label", "kind", "filename", "email_subject", "account_email"} <= set(item)
    assert item["status_label"] == "Waiting"
    assert logged_in.get("/api/v1/documents/", {"kind": "pdf"}).json()["count"] == 1
    assert logged_in.get("/api/v1/documents/", {"status": "approved"}).json()["count"] == 0
    assert logged_in.get("/api/v1/documents/", {"status": "nope"}).status_code == 400


def test_delete_removes_row_file_and_empty_email(logged_in, conn, google, storage_dir):
    mock_message(google)
    doc_id = do_import(logged_in, conn, ["2"]).json()["items"][0]["document_id"]
    assert len(list(Path(storage_dir).rglob("*.bin"))) == 1
    res = logged_in.delete(f"/api/v1/documents/{doc_id}/")
    assert res.status_code == 204
    assert Document.objects.count() == 0 and SourceFile.objects.count() == 0 and EmailMessage.objects.count() == 0
    assert list(Path(storage_dir).rglob("*.bin")) == []


def test_deleting_user_removes_files(logged_in, conn, google, storage_dir, user):
    mock_message(google)
    do_import(logged_in, conn, ["2", "3"])
    user.delete()
    assert list(Path(storage_dir).rglob("*.bin")) == []


def test_requires_login(client):
    assert client.get("/api/v1/documents/").status_code == 401


def test_nothing_sensitive_is_logged(logged_in, conn, google, caplog):
    mock_message(google)
    with caplog.at_level("DEBUG"):
        do_import(logged_in, conn, ["2"], include_body=True)
    text = caplog.text
    assert "invoice-001" not in text and "INV-001" not in text and "ya29" not in text


def test_message_list_has_attachment_flag(logged_in, conn, google):
    google.add(responses.GET, GMAIL, json={"messages": [{"id": "m1", "threadId": "t1"}], "resultSizeEstimate": 1})
    google.add(responses.GET, re.compile(rf"{GMAIL}/m1\?.*"), json=full_message())
    res = logged_in.get(f"/api/v1/email-connections/{conn.pk}/messages/")
    assert res.json()["results"][0]["has_attachments"] is True
    call = next(c for c in google.calls if "/messages/m1" in c.request.url)
    assert parse_qs(urlparse(call.request.url).query)["format"] == ["metadata"]
