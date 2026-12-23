import logging

from common.logging import RedactSecretsFilter, redact


def test_redacts_tokens_codes_and_jwts():
    text = (
        'access_token=ya29.abc123 refresh_token: "1//0gXYZ" code=4/0AbCd '
        "Authorization: Bearer eyJhbGciOi.eyJzdWIiOi.sig123 client_secret=shh"
    )
    out = redact(text)
    for secret in ("ya29.abc123", "1//0gXYZ", "4/0AbCd", "eyJhbGciOi", "shh"):
        assert secret not in out
    assert "[REDACTED]" in out


def test_filter_applies_to_log_args():
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "token exchange %s", ("refresh_token=1//secret",), None)
    RedactSecretsFilter().filter(record)
    assert "1//secret" not in record.getMessage()


def test_oauth_callback_url_code_is_redacted():
    line = '"GET /api/v1/email-connections/gmail/callback/?state=abc&code=4/0AeanS0b-secret&scope=email HTTP/1.1" 302'
    out = redact(line)
    assert "4/0AeanS0b-secret" not in out
    assert "scope=email" in out


def test_server_logger_uses_redaction():
    from django.conf import settings

    assert "redact" in settings.LOGGING["handlers"]["django.server"]["filters"]
