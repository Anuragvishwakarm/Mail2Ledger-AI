"""
Encryption at rest for OAuth tokens.

Uses Fernet (AES-128-CBC + HMAC-SHA256) from the `cryptography` package.
TOKEN_ENCRYPTION_KEYS holds one or more keys, newest first: new data is
encrypted with the first key, and any listed key can decrypt. To rotate,
put a new key first, keep the old one after it, then run
`python manage.py rotate_token_encryption`.
"""

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class DecryptionError(Exception):
    pass


@lru_cache(maxsize=1)
def _fernet(keys: tuple[str, ...]) -> MultiFernet:
    if not keys:
        raise ImproperlyConfigured(
            "TOKEN_ENCRYPTION_KEYS is not set. Run `python manage.py generate_encryption_key` "
            "and put the value in backend/.env."
        )
    try:
        return MultiFernet([Fernet(k.encode()) for k in keys])
    except ValueError as exc:
        raise ImproperlyConfigured("TOKEN_ENCRYPTION_KEYS contains an invalid key.") from exc


def get_fernet() -> MultiFernet:
    return _fernet(tuple(k.strip() for k in settings.TOKEN_ENCRYPTION_KEYS if k.strip()))


def encrypt(plaintext: str) -> str:
    if not plaintext:
        return ""
    return get_fernet().encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return get_fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise DecryptionError("Stored credential could not be decrypted with the configured keys.") from exc


def rotate(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    return get_fernet().rotate(ciphertext.encode()).decode()


def generate_key() -> str:
    return Fernet.generate_key().decode()


def encrypt_bytes(data: bytes) -> bytes:
    """Encrypt a file's bytes (documents on disk use the same keys as tokens)."""
    return get_fernet().encrypt(data)


def decrypt_bytes(data: bytes) -> bytes:
    try:
        return get_fernet().decrypt(data)
    except InvalidToken as exc:
        raise DecryptionError("Stored file could not be decrypted with the configured keys.") from exc
