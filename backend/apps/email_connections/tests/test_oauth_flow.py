from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import responses
from django.db import connection as db_connection

from apps.email_connections.models import ConnectionEvent, ConnectionStatus, EmailConnection, OAuthState
from common import crypto

from .conftest import TOKEN_URL, connect_account, id_token_claims, start_connect, token_response

pytestmark = pytest.mark.django_db
CALLBACK = "/api/v1/email-connections/gmail/callback/"


def _result(res):
    assert res.status_code == 302
    return parse_qs(urlparse(res["Location"]).query)["result"][0]


# --- OAuth initiation -------------------------------------------------------------


def test_connect_requires_login():
    from rest_framework.test import APIClient

    assert APIClient().post("/api/v1/email-connections/gmail/connect/").status_code == 401


def test_connect_builds_google_url_with_pkce_and_state(logged_in, settings):
    url, state = start_connect(logged_in)
    parsed = urlparse(url)
    q = parse_qs(parsed.query)
    assert parsed.netloc == "accounts.google.com"
    assert q["client_id"] == [settings.GOOGLE_CLIENT_ID]
    assert q["redirect_uri"] == [settings.GOOGLE_REDIRECT_URI]
    assert q["code_challenge_method"] == ["S256"]
    assert len(q["code_challenge"][0]) == 43
    assert q["access_type"] == ["offline"]
    assert "consent" in q["prompt"][0]
    scopes = q["scope"][0].split()
    assert "openid" in scopes and not any("gmail" in s for s in scopes)
    # The client secret never leaves the server.
    assert settings.GOOGLE_CLIENT_SECRET and settings.GOOGLE_CLIENT_SECRET not in url
    # State is stored only as a hash, with an encrypted PKCE verifier.
    row = OAuthState.objects.get()
    assert row.state_hash != state and len(row.state_hash) == 64
    assert crypto.decrypt(row.encrypted_code_verifier)
    assert logged_in.cookies["m2l_oauth_state"].value == state


def test_connect_requests_gmail_readonly_only_when_enabled(logged_in, settings):
    settings.GMAIL_READ_ENABLED = True
    url, _ = start_connect(logged_in)
    scopes = parse_qs(urlparse(url).query)["scope"][0].split()
    assert "https://www.googleapis.com/auth/gmail.readonly" in scopes
    assert not any(s.endswith(("gmail.modify", "gmail.send", "mail.google.com/")) for s in scopes)


def test_connect_when_google_not_configured(logged_in, settings):
    settings.GOOGLE_CLIENT_ID = ""
    res = logged_in.post("/api/v1/email-connections/gmail/connect/", {}, format="json")
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "provider_not_configured"


def test_connect_requires_csrf(logged_in):
    logged_in.credentials()
    assert logged_in.post("/api/v1/email-connections/gmail/connect/", {}, format="json").status_code == 403


# --- Callback: success --------------------------------------------------------------


def test_successful_callback_stores_encrypted_tokens(logged_in, user, google, settings):
    res = connect_account(logged_in, google)
    assert _result(res) == "connected"
    assert res["Location"].startswith(f"{settings.FRONTEND_URL}/email-connections?")
    conn = EmailConnection.objects.get()
    assert conn.user == user
    assert conn.email_address == "owner@gmail.com"
    assert conn.provider_account_id == "google-sub-1"
    assert conn.connection_status == ConnectionStatus.CONNECTED
    assert crypto.decrypt(conn.encrypted_access_token) == "ya29.access-1"
    assert crypto.decrypt(conn.encrypted_refresh_token) == "1//refresh-1"
    assert conn.token_expiry > datetime.now(UTC)
    # Raw database columns never hold plaintext tokens.
    with db_connection.cursor() as cur:
        cur.execute("SELECT encrypted_access_token, encrypted_refresh_token FROM email_connections_emailconnection")
        raw = " ".join(cur.fetchone())
    assert "ya29.access-1" not in raw and "1//refresh-1" not in raw
    # Token exchange used PKCE and the authorization code.
    body = parse_qs(google.calls[0].request.body)
    assert body["code"] == ["4/auth-code"] and body["code_verifier"][0]
    assert ConnectionEvent.objects.filter(event_type="connected").count() == 1
    assert OAuthState.objects.count() == 0  # single use


def test_callback_redirect_contains_no_secrets(logged_in, google):
    res = connect_account(logged_in, google)
    for secret in ("ya29", "1//", "4/auth-code", "code="):
        assert secret not in res["Location"]


# --- Callback: failures -------------------------------------------------------------


def test_permission_denied(logged_in):
    _, state = start_connect(logged_in)
    res = logged_in.get(CALLBACK, {"state": state, "error": "access_denied"})
    assert _result(res) == "denied"
    assert EmailConnection.objects.count() == 0


def test_unknown_state_rejected(logged_in, google):
    start_connect(logged_in)
    res = logged_in.get(CALLBACK, {"state": "forged-state", "code": "4/x"})
    assert _result(res) == "invalid_state"
    assert len(google.calls) == 0


def test_state_is_single_use(logged_in, google):
    _, state = start_connect(logged_in)
    google.add(responses.POST, TOKEN_URL, json=token_response())
    with id_token_claims():
        assert _result(logged_in.get(CALLBACK, {"state": state, "code": "4/x"})) == "connected"
        logged_in.cookies["m2l_oauth_state"] = state
        assert _result(logged_in.get(CALLBACK, {"state": state, "code": "4/x"})) == "invalid_state"


def test_expired_state_rejected(logged_in, google):
    _, state = start_connect(logged_in)
    OAuthState.objects.update(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    assert _result(logged_in.get(CALLBACK, {"state": state, "code": "4/x"})) == "invalid_state"
    assert len(google.calls) == 0


def test_state_from_another_browser_rejected(logged_in, google):
    """Login-CSRF defence: a victim cannot be tricked into finishing an attacker's flow."""
    from rest_framework.test import APIClient

    _, state = start_connect(logged_in)
    victim_browser = APIClient()
    assert _result(victim_browser.get(CALLBACK, {"state": state, "code": "4/x"})) == "invalid_state"
    assert len(google.calls) == 0


def test_invalid_authorization_code(logged_in, google):
    _, state = start_connect(logged_in)
    google.add(responses.POST, TOKEN_URL, json={"error": "invalid_grant"}, status=400)
    assert _result(logged_in.get(CALLBACK, {"state": state, "code": "bad"})) == "failed"
    assert EmailConnection.objects.count() == 0
    assert ConnectionEvent.objects.filter(event_type="connect_failed").exists()


def test_google_outage_during_exchange(logged_in, google):
    _, state = start_connect(logged_in)
    google.add(responses.POST, TOKEN_URL, status=503)
    assert _result(logged_in.get(CALLBACK, {"state": state, "code": "4/x"})) == "failed"


def test_unverifiable_id_token(logged_in, google):
    from unittest import mock

    from apps.email_connections.providers.gmail import oauth

    _, state = start_connect(logged_in)
    google.add(responses.POST, TOKEN_URL, json=token_response())
    with mock.patch.object(oauth.google_id_token, "verify_oauth2_token", side_effect=ValueError("bad sig")):
        assert _result(logged_in.get(CALLBACK, {"state": state, "code": "4/x"})) == "failed"
    assert EmailConnection.objects.count() == 0


def test_missing_scope_is_reported_and_grant_revoked(logged_in, google, settings):
    settings.GMAIL_READ_ENABLED = True
    _, state = start_connect(logged_in)
    google.add(responses.POST, TOKEN_URL, json=token_response())  # user unticked Gmail access
    google.add(responses.POST, "https://oauth2.googleapis.com/revoke", status=200)
    with id_token_claims():
        assert _result(logged_in.get(CALLBACK, {"state": state, "code": "4/x"})) == "scope_missing"
    assert EmailConnection.objects.count() == 0
    assert any("revoke" in c.request.url for c in google.calls)


def test_missing_refresh_token_needs_reauthorization(logged_in, google):
    res = connect_account(logged_in, google, refresh=None)
    assert _result(res) == "connected"
    assert EmailConnection.objects.get().connection_status == ConnectionStatus.AUTHORIZATION_REQUIRED


# --- Account identification and duplicates ---------------------------------------------


def test_duplicate_account_updates_existing_row(logged_in, google):
    connect_account(logged_in, google)
    res = connect_account(logged_in, google, access="ya29.access-2", refresh="1//refresh-2")
    assert _result(res) == "already_connected"
    conn = EmailConnection.objects.get()
    assert crypto.decrypt(conn.encrypted_refresh_token) == "1//refresh-2"


def test_account_identified_by_google_sub_not_email(logged_in, google):
    connect_account(logged_in, google, email="old@gmail.com")
    connect_account(logged_in, google, email="renamed@gmail.com")
    conn = EmailConnection.objects.get()
    assert conn.email_address == "renamed@gmail.com"


def test_multiple_accounts_keep_separate_credentials(logged_in, google):
    connect_account(logged_in, google, sub="sub-a", email="a@gmail.com", access="ya29.a", refresh="1//a")
    connect_account(logged_in, google, sub="sub-b", email="b@gmail.com", access="ya29.b", refresh="1//b")
    a = EmailConnection.objects.get(provider_account_id="sub-a")
    b = EmailConnection.objects.get(provider_account_id="sub-b")
    assert crypto.decrypt(a.encrypted_refresh_token) == "1//a"
    assert crypto.decrypt(b.encrypted_refresh_token) == "1//b"


def test_reconnect_after_disconnect(logged_in, google):
    connect_account(logged_in, google)
    conn = EmailConnection.objects.get()
    google.add(responses.POST, "https://oauth2.googleapis.com/revoke", status=200)
    logged_in.delete(f"/api/v1/email-connections/{conn.pk}/")
    res = connect_account(logged_in, google)
    assert _result(res) == "reconnected"
    conn.refresh_from_db()
    assert conn.connection_status == ConnectionStatus.CONNECTED
    assert EmailConnection.objects.count() == 1


def test_reauthorize_with_a_different_google_account_is_refused(logged_in, google):
    connect_account(logged_in, google, sub="sub-a")
    conn = EmailConnection.objects.get()
    _, state = start_connect(logged_in, connection_id=str(conn.pk))
    google.add(responses.POST, TOKEN_URL, json=token_response())
    google.add(responses.POST, "https://oauth2.googleapis.com/revoke", status=200)
    with id_token_claims(sub="sub-z", email="other@gmail.com"):
        assert _result(logged_in.get(CALLBACK, {"state": state, "code": "4/x"})) == "account_mismatch"
    assert EmailConnection.objects.count() == 1


def test_connect_when_encryption_key_missing(logged_in, settings):
    settings.TOKEN_ENCRYPTION_KEYS = []
    res = logged_in.post("/api/v1/email-connections/gmail/connect/", {}, format="json")
    assert res.status_code == 503
    assert "generate_encryption_key" in res.json()["error"]["message"]
