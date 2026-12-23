import re

import pytest
from django.core import mail
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

REGISTER = "/api/v1/auth/register/"
LOGIN = "/api/v1/auth/login/"
LOGOUT = "/api/v1/auth/logout/"
REFRESH = "/api/v1/auth/token/refresh/"
ME = "/api/v1/auth/me/"


def _register_payload(**overrides):
    data = {
        "full_name": "Bob Builder",
        "email": "Bob@Example.com",
        "password": "Str0ng-Passw0rd!",
        "password_confirm": "Str0ng-Passw0rd!",
    }
    data.update(overrides)
    return data


# --- Registration -------------------------------------------------------------


def test_register_creates_user_and_sets_auth_cookies(client):
    res = client.post(REGISTER, _register_payload(), format="json")
    assert res.status_code == 201
    assert res.json()["email"] == "bob@example.com"
    user = User.objects.get(email="bob@example.com")
    assert user.full_name == "Bob Builder"
    assert user.password.startswith("md5$") or user.password.startswith("pbkdf2")
    assert user.check_password("Str0ng-Passw0rd!")
    for name in ("m2l_access", "m2l_refresh", "m2l_session"):
        assert res.cookies[name]["httponly"]
    assert res.cookies["m2l_refresh"]["path"] == "/api/v1/auth/"


def test_register_rejects_duplicate_email_case_insensitive(client, user):
    res = client.post(REGISTER, _register_payload(email="ALICE@example.com"), format="json")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "validation_error"
    assert "email" in res.json()["error"]["details"]


def test_register_rejects_mismatched_passwords(client):
    res = client.post(REGISTER, _register_payload(password_confirm="Different-Passw0rd!"), format="json")
    assert res.status_code == 400
    assert "password_confirm" in res.json()["error"]["details"]


def test_register_rejects_weak_password(client):
    res = client.post(REGISTER, _register_payload(password="12345678", password_confirm="12345678"), format="json")
    assert res.status_code == 400
    assert not User.objects.filter(email="bob@example.com").exists()


def test_register_requires_csrf_header():
    c = APIClient(enforce_csrf_checks=True)
    c.get("/api/v1/auth/csrf/")
    res = c.post(REGISTER, _register_payload(), format="json")
    assert res.status_code == 403
    assert "CSRF" in res.json()["error"]["message"]


# --- Login / logout -----------------------------------------------------------


def test_login_success_returns_profile_without_tokens(client, user, password):
    res = client.post(LOGIN, {"email": "ALICE@example.com", "password": password}, format="json")
    assert res.status_code == 200
    body = res.json()
    assert body["email"] == "alice@example.com"
    assert not any("token" in key for key in body)
    assert "m2l_access" in res.cookies


def test_login_wrong_password_and_unknown_email_look_identical(client, user):
    bad_pw = client.post(LOGIN, {"email": user.email, "password": "wrong-password-1"}, format="json")
    no_user = client.post(LOGIN, {"email": "nobody@example.com", "password": "wrong-password-1"}, format="json")
    assert bad_pw.status_code == no_user.status_code == 400
    assert bad_pw.json()["error"]["message"] == no_user.json()["error"]["message"] == "Invalid email or password."


def test_login_inactive_user_rejected(client, user, password):
    user.is_active = False
    user.save()
    res = client.post(LOGIN, {"email": user.email, "password": password}, format="json")
    assert res.status_code == 400


def test_login_is_rate_limited(client, user):
    for _ in range(5):
        client.post(LOGIN, {"email": user.email, "password": "wrong-password-1"}, format="json")
    res = client.post(LOGIN, {"email": user.email, "password": "wrong-password-1"}, format="json")
    assert res.status_code == 429
    assert res.json()["error"]["code"] == "throttled"


def test_logout_clears_cookies_and_blacklists_refresh(logged_in):
    old_refresh = logged_in.cookies["m2l_refresh"].value
    res = logged_in.post(LOGOUT)
    assert res.status_code == 204
    assert res.cookies["m2l_access"].value == ""
    # The old refresh token can no longer be used.
    logged_in.cookies["m2l_refresh"] = old_refresh
    res = logged_in.post(REFRESH)
    assert res.status_code == 401


# --- Session / protected endpoints --------------------------------------------


def test_me_requires_authentication():
    res = APIClient().get(ME)
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "not_authenticated"


def test_me_returns_current_user(logged_in, user):
    res = logged_in.get(ME)
    assert res.status_code == 200
    assert res.json() == {
        "id": user.id,
        "full_name": "Alice Able",
        "email": "alice@example.com",
        "created_at": res.json()["created_at"],
    }


def test_me_patch_updates_name_but_not_email(logged_in):
    res = logged_in.patch(ME, {"full_name": "Alice Updated", "email": "evil@example.com"}, format="json")
    assert res.status_code == 200
    assert res.json()["full_name"] == "Alice Updated"
    assert res.json()["email"] == "alice@example.com"


def test_cookie_authenticated_write_requires_csrf(logged_in):
    logged_in.credentials()  # drop the X-CSRFToken header
    res = logged_in.patch(ME, {"full_name": "Mallory"}, format="json")
    assert res.status_code == 403


def test_tampered_access_token_rejected(logged_in):
    token = logged_in.cookies["m2l_access"].value
    logged_in.cookies["m2l_access"] = token[:-4] + "abcd"
    assert logged_in.get(ME).status_code == 401


def test_bearer_header_works_for_api_clients(logged_in):
    token = logged_in.cookies["m2l_access"].value
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert c.get(ME).status_code == 200


def test_refresh_rotates_tokens(logged_in):
    old_refresh = logged_in.cookies["m2l_refresh"].value
    res = logged_in.post(REFRESH)
    assert res.status_code == 200
    new_refresh = res.cookies["m2l_refresh"].value
    assert new_refresh and new_refresh != old_refresh
    # Old refresh token is blacklisted after rotation.
    logged_in.cookies["m2l_refresh"] = old_refresh
    assert logged_in.post(REFRESH).status_code == 401


def test_refresh_without_cookie_is_401(client):
    assert client.post(REFRESH).status_code == 401


# --- Password change and reset ------------------------------------------------


def test_password_change(logged_in, user, password):
    res = logged_in.post(
        "/api/v1/auth/password/change/",
        {"current_password": password, "new_password": "An0ther-Str0ng-Pass"},
        format="json",
    )
    assert res.status_code == 204
    user.refresh_from_db()
    assert user.check_password("An0ther-Str0ng-Pass")


def test_password_change_wrong_current(logged_in):
    res = logged_in.post(
        "/api/v1/auth/password/change/",
        {"current_password": "not-it-123", "new_password": "An0ther-Str0ng-Pass"},
        format="json",
    )
    assert res.status_code == 400


def test_password_reset_flow(client, user):
    res = client.post("/api/v1/auth/password/reset/", {"email": user.email}, format="json")
    assert res.status_code == 202
    assert len(mail.outbox) == 1
    link = re.search(r"uid=([^&\s]+)&token=([^\s]+)", mail.outbox[0].body)
    uid, token = link.group(1), link.group(2)

    res = client.post(
        "/api/v1/auth/password/reset/confirm/",
        {"uid": uid, "token": token, "new_password": "Brand-New-Passw0rd"},
        format="json",
    )
    assert res.status_code == 204
    user.refresh_from_db()
    assert user.check_password("Brand-New-Passw0rd")

    # The same link cannot be used twice.
    res = client.post(
        "/api/v1/auth/password/reset/confirm/",
        {"uid": uid, "token": token, "new_password": "Yet-Another-Passw0rd"},
        format="json",
    )
    assert res.status_code == 400


def test_password_reset_unknown_email_gives_same_answer(client):
    res = client.post("/api/v1/auth/password/reset/", {"email": "ghost@example.com"}, format="json")
    assert res.status_code == 202
    assert len(mail.outbox) == 0


def test_password_reset_bad_token(client, user):
    res = client.post(
        "/api/v1/auth/password/reset/confirm/",
        {"uid": "MQ", "token": "bad-token", "new_password": "Brand-New-Passw0rd"},
        format="json",
    )
    assert res.status_code == 400
    assert res.json()["error"]["message"] == "This reset link is invalid or has expired."


# --- API docs -------------------------------------------------------------------


def test_openapi_schema_is_served():
    res = APIClient().get("/api/schema/")
    assert res.status_code == 200
    assert b"/api/v1/auth/login/" in res.content


# --- Milestone 7 hardening ----------------------------------------------------------


def test_password_change_logs_out_other_sessions(logged_in, user, password):
    other_device = APIClient(enforce_csrf_checks=True)
    other_device.get("/api/v1/auth/csrf/")
    other_device.credentials(HTTP_X_CSRFTOKEN=other_device.cookies["csrftoken"].value)
    other_device.post(LOGIN, {"email": user.email, "password": password}, format="json")

    res = logged_in.post(
        "/api/v1/auth/password/change/",
        {"current_password": password, "new_password": "An0ther-Str0ng-Pass"},
        format="json",
    )
    assert res.status_code == 204
    assert other_device.post(REFRESH).status_code == 401  # other device can no longer renew
    assert logged_in.post(REFRESH).status_code == 200  # this browser got fresh tokens


def test_password_reset_logs_out_all_sessions(logged_in, user):
    from django.contrib.auth.tokens import default_token_generator
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    user.refresh_from_db()  # login changed last_login, which the reset token depends on
    anon = APIClient()
    res = anon.post(
        "/api/v1/auth/password/reset/confirm/",
        {
            "uid": urlsafe_base64_encode(force_bytes(user.pk)),
            "token": default_token_generator.make_token(user),
            "new_password": "Brand-New-Passw0rd",
        },
        format="json",
    )
    assert res.status_code == 204
    assert logged_in.post(REFRESH).status_code == 401


def test_inactive_user_token_rejected(logged_in, user):
    user.is_active = False
    user.save()
    assert logged_in.get(ME).status_code == 401


def test_client_ip_respects_trusted_proxy_count(rf, settings):
    from common.request import client_ip

    req = rf.get("/", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9", REMOTE_ADDR="127.0.0.1")
    settings.TRUSTED_PROXY_COUNT = 0
    assert client_ip(req) == "127.0.0.1"  # header ignored unless proxies are trusted
    settings.TRUSTED_PROXY_COUNT = 1
    assert client_ip(req) == "203.0.113.9"  # the address our own proxy saw, not the spoofed one
