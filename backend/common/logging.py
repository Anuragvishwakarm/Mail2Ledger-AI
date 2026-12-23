"""
Logging filter that removes secrets before anything is written.

Never rely on remembering not to log a token: this filter masks OAuth tokens,
authorization codes, JWTs, passwords and client secrets wherever they appear
in a log message or its arguments.
"""

import logging
import re

SENSITIVE_KEYS = (
    "access_token",
    "refresh_token",
    "id_token",
    "code",
    "code_verifier",
    "client_secret",
    "password",
    "authorization",
    "token",
)

_KEY_PATTERN = re.compile(
    r"""(?P<key>["']?(?:%s)["']?\s*[:=]\s*)(?P<q>["']?)(?P<val>[^"'&\s,}]+)""" % "|".join(SENSITIVE_KEYS),
    re.IGNORECASE,
)
_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_GOOGLE_TOKEN = re.compile(r"\b(ya29\.[A-Za-z0-9_\-.]+|1//[A-Za-z0-9_\-]+)")

MASK = "[REDACTED]"


def redact(text: str) -> str:
    text = _KEY_PATTERN.sub(lambda m: f"{m.group('key')}{m.group('q')}{MASK}", text)
    text = _BEARER.sub(rf"\1{MASK}", text)
    text = _JWT.sub(MASK, text)
    text = _GOOGLE_TOKEN.sub(MASK, text)
    return text


class RedactSecretsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # pragma: no cover - malformed log call
            return True
        record.msg = redact(message)
        record.args = ()
        return True
