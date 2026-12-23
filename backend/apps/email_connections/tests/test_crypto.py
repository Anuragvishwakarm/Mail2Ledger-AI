import pytest
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured

from common import crypto


def test_round_trip_and_not_plaintext():
    token = "1//refresh-secret"
    encrypted = crypto.encrypt(token)
    assert token not in encrypted
    assert crypto.decrypt(encrypted) == token


def test_wrong_key_cannot_decrypt(settings):
    encrypted = crypto.encrypt("secret")
    settings.TOKEN_ENCRYPTION_KEYS = [Fernet.generate_key().decode()]
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt(encrypted)


def test_key_rotation(settings):
    old = settings.TOKEN_ENCRYPTION_KEYS[0]
    encrypted = crypto.encrypt("secret")
    new = Fernet.generate_key().decode()
    settings.TOKEN_ENCRYPTION_KEYS = [new, old]
    rotated = crypto.rotate(encrypted)
    settings.TOKEN_ENCRYPTION_KEYS = [new]
    assert crypto.decrypt(rotated) == "secret"


def test_missing_key_gives_clear_error(settings):
    settings.TOKEN_ENCRYPTION_KEYS = []
    with pytest.raises(ImproperlyConfigured, match="generate_encryption_key"):
        crypto.encrypt("x")
