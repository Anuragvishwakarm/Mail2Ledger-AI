import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from apps.email_connections.models import ConnectionStatus, EmailConnection
from apps.email_connections.providers.gmail import scopes

from .conftest import TOKEN_URL, connect_account, token_response

pytestmark = pytest.mark.django_db

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
READ_SCOPE_STR = " ".join(scopes.READ_SCOPES)


@pytest.fixture
def read_enabled(settings):
    settings.GMAIL_READ_ENABLED = True


@pytest.fixture
def conn(logged_in, google, read_enabled):
    connect_account(logged_in, google, scope=READ_SCOPE_STR)
    return EmailConnection.objects.get()


def _meta(i, unread=False):
    return {
        "id": f"m{i}",
        "threadId": f"t{i}",
        "labelIds": ["INBOX", "UNREAD"] if unread else ["INBOX"],
        "snippet": "Invoice &amp; receipt attached",
        "internalDate": "1765180800000",
        "payload": {
            "headers": [
                {"name": "From", "value": f"Vendor {i} <vendor{i}@example.com>"},
                {"name": "To", "value": "owner@gmail.com"},
                {"name": "Subject", "value": f"Invoice {i}"},
                {"name": "Date", "value": "Mon, 8 Dec 2025 08:00:00 +0000"},
            ]
        },
    }


def _mock_gmail(google, count=2, next_token="page-2"):
    body = {"messages": [{"id": f"m{i}", "threadId": f"t{i}"} for i in range(count)], "resultSizeEstimate": 40}
    if next_token:
        body["nextPageToken"] = next_token
    google.add(responses.GET, GMAIL, json=body)
    for i in range(count):
        google.add(responses.GET, f"{GMAIL}/m{i}", json=_meta(i, unread=i == 0))


def url(c, **params):
    return f"/api/v1/email-connections/{c.pk}/messages/"


def test_lists_messages_with_headers_snippet_and_unread(logged_in, conn, google):
    _mock_gmail(google)
    res = logged_in.get(url(conn), {"page_size": 2})
    assert res.status_code == 200, res.content
    data = res.json()
    assert data["next_page_token"] == "page-2"
    first = data["results"][0]
    assert first["sender"] == "Vendor 0 <vendor0@example.com>"
    assert first["to"] == "owner@gmail.com"
    assert first["subject"] == "Invoice 0"
    assert first["snippet"] == "Invoice & receipt attached"
    assert first["is_unread"] is True and data["results"][1]["is_unread"] is False
    assert first["received_at"].startswith("2025-12-08")
    # Only metadata is requested: never full bodies or attachments.
    for call in google.calls:
        if "/messages/m" in call.request.url:
            q = parse_qs(urlparse(call.request.url).query)
            assert q["format"] == ["metadata"]
    conn.refresh_from_db()
    assert conn.last_successful_sync is not None


def test_pagination_and_search_are_passed_to_gmail(logged_in, conn, google):
    _mock_gmail(google, count=1, next_token=None)
    res = logged_in.get(url(conn), {"page_size": 5, "page_token": "page-2", "q": "invoice"})
    assert res.status_code == 200
    assert res.json()["next_page_token"] is None
    list_call = [c for c in google.calls if urlparse(c.request.url).path.endswith("/messages")][0]
    q = parse_qs(urlparse(list_call.request.url).query)
    assert q == {"maxResults": ["5"], "pageToken": ["page-2"], "q": ["invoice"]}


def test_page_size_is_capped(logged_in, conn):
    assert logged_in.get(url(conn), {"page_size": 500}).status_code == 400


def test_empty_mailbox(logged_in, conn, google):
    google.add(responses.GET, GMAIL, json={"resultSizeEstimate": 0})
    res = logged_in.get(url(conn))
    assert res.json() == {"results": [], "next_page_token": None, "result_size_estimate": 0}


def test_account_without_gmail_scope_must_reauthorize(logged_in, google, read_enabled, settings):
    settings.GMAIL_READ_ENABLED = False
    connect_account(logged_in, google)  # identity scopes only (Milestones 3-5)
    c = EmailConnection.objects.get()
    settings.GMAIL_READ_ENABLED = True
    listed = logged_in.get("/api/v1/email-connections/").json()["results"][0]
    assert listed["status"] == "authorization_required" and listed["needs_reconnect"] is True
    res = logged_in.get(url(c))
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "authorization_required"
    assert not any("gmail.googleapis.com" in call.request.url for call in google.calls)


def test_gmail_insufficient_permission(logged_in, conn, google):
    google.add(
        responses.GET,
        GMAIL,
        status=403,
        json={"error": {"code": 403, "errors": [{"reason": "insufficientPermissions"}], "status": "PERMISSION_DENIED"}},
    )
    res = logged_in.get(url(conn))
    assert res.status_code == 409
    conn.refresh_from_db()
    assert conn.connection_status == ConnectionStatus.AUTHORIZATION_REQUIRED


def test_rate_limit_is_reported(logged_in, conn, google):
    google.add(
        responses.GET, GMAIL, status=429, json={"error": {"code": 429, "errors": [{"reason": "rateLimitExceeded"}]}}
    )
    res = logged_in.get(url(conn))
    assert res.status_code == 429
    assert res.json()["error"]["code"] == "gmail_rate_limited"


def test_gmail_outage(logged_in, conn, google):
    google.add(responses.GET, GMAIL, status=503)
    res = logged_in.get(url(conn))
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "gmail_unavailable"


def test_expired_access_token_is_refreshed_first(logged_in, conn, google):
    EmailConnection.objects.filter(pk=conn.pk).update(token_expiry=datetime.now(UTC) - timedelta(minutes=5))
    google.add(
        responses.POST,
        TOKEN_URL,
        json=token_response(access="ya29.fresh", refresh=None, id_token=None, scope=READ_SCOPE_STR),
    )
    _mock_gmail(google, count=1)
    assert logged_in.get(url(conn)).status_code == 200
    gmail_calls = [c for c in google.calls if "gmail.googleapis.com" in c.request.url]
    assert all(c.request.headers["Authorization"] == "Bearer ya29.fresh" for c in gmail_calls)


def test_401_triggers_one_refresh_and_retry(logged_in, conn, google):
    google.add(responses.GET, GMAIL, status=401, json={"error": {"code": 401}})
    google.add(
        responses.POST,
        TOKEN_URL,
        json=token_response(access="ya29.retry", refresh=None, id_token=None, scope=READ_SCOPE_STR),
    )
    google.add(responses.GET, GMAIL, json={"messages": [{"id": "m0"}], "resultSizeEstimate": 1})
    google.add(responses.GET, f"{GMAIL}/m0", json=_meta(0))
    assert logged_in.get(url(conn)).status_code == 200


def test_revoked_access_while_reading(logged_in, conn, google):
    google.add(responses.GET, GMAIL, status=401, json={"error": {"code": 401}})
    google.add(responses.POST, TOKEN_URL, status=400, json={"error": "invalid_grant"})
    res = logged_in.get(url(conn))
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "access_revoked"


def test_other_user_cannot_read_messages(conn, other_user, google):
    from rest_framework.test import APIClient

    c = APIClient()
    c.post("/api/v1/auth/login/", {"email": other_user.email, "password": "Str0ng-Passw0rd!"}, format="json")
    assert c.get(url(conn)).status_code == 404
    assert not any("gmail.googleapis.com" in call.request.url for call in google.calls)


def test_disconnected_account_cannot_be_read(logged_in, conn, google):
    EmailConnection.objects.filter(pk=conn.pk).update(connection_status=ConnectionStatus.DISCONNECTED)
    assert logged_in.get(url(conn)).status_code == 409


def test_message_content_is_not_logged(logged_in, conn, google, caplog):
    _mock_gmail(google, count=1)
    with caplog.at_level("DEBUG"):
        logged_in.get(url(conn))
    assert "Invoice 0" not in caplog.text and "receipt attached" not in caplog.text
    assert not re.search(r"ya29\.[A-Za-z0-9]", caplog.text)
