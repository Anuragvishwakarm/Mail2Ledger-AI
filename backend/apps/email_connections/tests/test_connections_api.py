from datetime import UTC, datetime, timedelta

import pytest
import responses
from rest_framework.test import APIClient

from apps.email_connections.models import ConnectionEvent, ConnectionStatus, EmailConnection
from apps.email_connections.token_manager import ConnectionUnavailable, get_valid_access_token
from common import crypto

from .conftest import REVOKE_URL, TOKEN_URL, connect_account, token_response

pytestmark = pytest.mark.django_db
BASE = "/api/v1/email-connections/"


@pytest.fixture
def connected(logged_in, google):
    connect_account(logged_in, google)
    return EmailConnection.objects.get()


def _login(user, password="Str0ng-Passw0rd!"):
    c = APIClient(enforce_csrf_checks=True)
    c.get("/api/v1/auth/csrf/")
    c.credentials(HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value)
    assert c.post("/api/v1/auth/login/", {"email": user.email, "password": password}, format="json").status_code == 200
    return c


# --- Listing and detail -----------------------------------------------------------------


def test_list_shows_connection_without_tokens(logged_in, connected):
    res = logged_in.get(BASE)
    assert res.status_code == 200
    item = res.json()["results"][0]
    assert item["email_address"] == "owner@gmail.com"
    assert item["provider"] == "gmail" and item["status"] == "connected"
    text = res.content.decode()
    assert "token" not in text.replace("needs_reconnect", "")
    assert "ya29" not in text and "1//" not in text


def test_detail(logged_in, connected):
    res = logged_in.get(f"{BASE}{connected.pk}/")
    assert res.status_code == 200 and res.json()["id"] == str(connected.pk)


def test_list_requires_login():
    assert APIClient().get(BASE).status_code == 401


# --- Cross-user isolation -----------------------------------------------------------------


def test_other_user_cannot_see_or_touch_connection(connected, other_user, google):
    bob = _login(other_user)
    assert bob.get(BASE).json()["results"] == []
    for method, path in [
        ("get", f"{BASE}{connected.pk}/"),
        ("get", f"{BASE}{connected.pk}/status/"),
        ("post", f"{BASE}{connected.pk}/refresh/"),
        ("delete", f"{BASE}{connected.pk}/"),
    ]:
        assert getattr(bob, method)(path).status_code == 404, (method, path)
    res = bob.post(f"{BASE}gmail/connect/", {"connection_id": str(connected.pk)}, format="json")
    assert res.status_code == 404
    connected.refresh_from_db()
    assert connected.connection_status == ConnectionStatus.CONNECTED
    assert len(google.calls) == 1  # only the original token exchange


def test_same_gmail_on_two_users_is_isolated(logged_in, other_user, google):
    connect_account(logged_in, google, access="ya29.alice", refresh="1//alice")
    bob = _login(other_user)
    connect_account(bob, google, access="ya29.bob", refresh="1//bob")
    assert EmailConnection.objects.count() == 2
    alice_conn = EmailConnection.objects.get(user__email="alice@example.com")
    assert crypto.decrypt(alice_conn.encrypted_refresh_token) == "1//alice"


# --- Token refresh -------------------------------------------------------------------------


def test_refresh_updates_access_token(logged_in, connected, google):
    google.add(responses.POST, TOKEN_URL, json=token_response(access="ya29.new", refresh=None, id_token=None))
    res = logged_in.post(f"{BASE}{connected.pk}/refresh/")
    assert res.status_code == 200
    connected.refresh_from_db()
    assert crypto.decrypt(connected.encrypted_access_token) == "ya29.new"
    assert crypto.decrypt(connected.encrypted_refresh_token) == "1//refresh-1"  # kept


def test_revoked_token_marks_access_revoked(logged_in, connected, google):
    google.add(responses.POST, TOKEN_URL, json={"error": "invalid_grant"}, status=400)
    res = logged_in.post(f"{BASE}{connected.pk}/refresh/")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "access_revoked"
    connected.refresh_from_db()
    assert connected.connection_status == ConnectionStatus.ACCESS_REVOKED
    assert connected.encrypted_refresh_token == ""
    assert ConnectionEvent.objects.filter(event_type="revoked_detected").exists()


def test_temporary_google_error_marks_token_expired(logged_in, connected, google):
    google.add(responses.POST, TOKEN_URL, status=500)
    logged_in.post(f"{BASE}{connected.pk}/refresh/")
    connected.refresh_from_db()
    assert connected.connection_status == ConnectionStatus.TOKEN_EXPIRED
    assert crypto.decrypt(connected.encrypted_refresh_token) == "1//refresh-1"  # can retry later


def test_status_refreshes_only_when_expiring(logged_in, connected, google):
    res = logged_in.get(f"{BASE}{connected.pk}/status/")
    assert res.json()["status"] == "connected"
    assert len(google.calls) == 1  # still fresh: no refresh call

    EmailConnection.objects.filter(pk=connected.pk).update(token_expiry=datetime.now(UTC) - timedelta(minutes=1))
    google.add(responses.POST, TOKEN_URL, json=token_response(access="ya29.new", refresh=None, id_token=None))
    assert logged_in.get(f"{BASE}{connected.pk}/status/").json()["status"] == "connected"
    assert len(google.calls) == 2


def test_get_valid_access_token_for_future_modules(connected, google):
    assert get_valid_access_token(connected) == "ya29.access-1"
    EmailConnection.objects.filter(pk=connected.pk).update(connection_status=ConnectionStatus.ACCESS_REVOKED)
    connected.refresh_from_db()
    with pytest.raises(ConnectionUnavailable):
        get_valid_access_token(connected)


# --- Disconnect -----------------------------------------------------------------------------


def test_disconnect_revokes_and_wipes(logged_in, connected, google):
    google.add(responses.POST, REVOKE_URL, status=200)
    res = logged_in.delete(f"{BASE}{connected.pk}/")
    assert res.status_code == 204
    connected.refresh_from_db()
    assert connected.connection_status == ConnectionStatus.DISCONNECTED
    assert connected.encrypted_access_token == connected.encrypted_refresh_token == ""
    revoke_call = [c for c in google.calls if c.request.url.startswith(REVOKE_URL)][0]
    assert "1%2F%2Frefresh-1" in revoke_call.request.body
    assert logged_in.get(BASE).json()["results"] == []
    assert logged_in.get(f"{BASE}?include=disconnected").json()["results"][0]["status"] == "disconnected"
    event = ConnectionEvent.objects.get(event_type="disconnected")
    assert event.ip_address == "127.0.0.1"


def test_disconnect_still_wipes_when_google_is_down(logged_in, connected, google):
    google.add(responses.POST, REVOKE_URL, status=503)
    assert logged_in.delete(f"{BASE}{connected.pk}/").status_code == 204
    connected.refresh_from_db()
    assert connected.encrypted_refresh_token == ""


def test_disconnect_skips_google_revoke_when_account_shared(logged_in, other_user, google):
    connect_account(logged_in, google)
    bob = _login(other_user)
    connect_account(bob, google)
    alice_conn = EmailConnection.objects.get(user__email="alice@example.com")
    logged_in.delete(f"{BASE}{alice_conn.pk}/")
    assert not any(c.request.url.startswith(REVOKE_URL) for c in google.calls)
    assert EmailConnection.objects.get(user=other_user).connection_status == ConnectionStatus.CONNECTED


def test_disconnect_requires_csrf(logged_in, connected):
    logged_in.credentials()
    assert logged_in.delete(f"{BASE}{connected.pk}/").status_code == 403


# --- Summary (dashboard) ------------------------------------------------------------------------


def test_summary_counts_and_activity(logged_in, google):
    connect_account(logged_in, google, sub="a", email="a@gmail.com")
    connect_account(logged_in, google, sub="b", email="b@gmail.com")
    EmailConnection.objects.filter(provider_account_id="b").update(connection_status=ConnectionStatus.ACCESS_REVOKED)
    data = logged_in.get(f"{BASE}summary/").json()
    assert (data["total"], data["active"], data["failed"]) == (2, 1, 1)
    assert data["recent_events"][0]["event_type"] == "connected"
