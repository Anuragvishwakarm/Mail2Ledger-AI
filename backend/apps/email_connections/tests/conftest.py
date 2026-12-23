from contextlib import contextmanager
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from apps.accounts.models import User
from apps.email_connections.providers.gmail import oauth as gmail_oauth
from apps.email_connections.providers.gmail import scopes

TOKEN_URL = gmail_oauth.TOKEN_ENDPOINT
REVOKE_URL = gmail_oauth.REVOKE_ENDPOINT
IDENTITY_SCOPE_STR = " ".join(scopes.IDENTITY_SCOPES)


@pytest.fixture(autouse=True)
def _identity_only_by_default(settings):
    """These tests are written for the sign-in-only Google flow. Tests of Inbox Preview turn
    gmail.readonly on themselves, so your GMAIL_READ_ENABLED in .env does not change results."""
    settings.GMAIL_READ_ENABLED = False


@pytest.fixture
def other_user(db):
    return User.objects.create_user(email="bob@example.com", password="Str0ng-Passw0rd!", full_name="Bob")


@pytest.fixture
def google():
    """Mocked Google HTTP endpoints. Nothing reaches the real Google in tests."""
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps


@contextmanager
def id_token_claims(sub="google-sub-1", email="owner@gmail.com"):
    claims = {"iss": "https://accounts.google.com", "sub": sub, "email": email, "email_verified": True}
    with mock.patch.object(gmail_oauth.google_id_token, "verify_oauth2_token", return_value=claims) as m:
        yield m


def token_response(
    access="ya29.access-1", refresh="1//refresh-1", scope=IDENTITY_SCOPE_STR, id_token="header.payload.sig"
):
    body = {"access_token": access, "expires_in": 3599, "scope": scope, "token_type": "Bearer"}
    if refresh:
        body["refresh_token"] = refresh
    if id_token:
        body["id_token"] = id_token
    return body


def start_connect(client, **body):
    res = client.post("/api/v1/email-connections/gmail/connect/", body, format="json")
    assert res.status_code == 200, res.content
    url = res.json()["authorization_url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    return url, state


def connect_account(client, google, sub="google-sub-1", email="owner@gmail.com", **token_kwargs):
    """Run the full connect + callback flow with mocked Google. Returns the callback response."""
    _, state = start_connect(client)
    google.add(responses.POST, TOKEN_URL, json=token_response(**token_kwargs), status=200)
    with id_token_claims(sub=sub, email=email):
        return client.get("/api/v1/email-connections/gmail/callback/", {"state": state, "code": "4/auth-code"})
