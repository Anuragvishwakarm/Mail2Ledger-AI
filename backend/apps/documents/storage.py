"""
Encrypted file storage for imported documents.

Files live under DOCUMENT_STORAGE_DIR/<user id>/<random id>.bin, encrypted with
the same Fernet keys as the Gmail tokens. Paths are never built from anything
the user or the email controls (file names are only kept in the database).
"""

import os
import uuid
from pathlib import Path

from django.conf import settings

from common import crypto


class StorageError(Exception):
    pass


def _root() -> Path:
    return Path(settings.DOCUMENT_STORAGE_DIR).resolve()


def _full_path(relative: str) -> Path:
    path = (_root() / relative).resolve()
    if _root() not in path.parents:
        raise StorageError("Invalid storage path.")
    return path


def save(user_id, data: bytes) -> str:
    """Encrypt and write data. Returns the relative storage path."""
    relative = f"{user_id}/{uuid.uuid4().hex}.bin"
    path = _full_path(relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "wb") as fh:
        fh.write(crypto.encrypt_bytes(data))
    os.replace(tmp, path)
    return relative


def read(relative: str) -> bytes:
    try:
        with open(_full_path(relative), "rb") as fh:
            return crypto.decrypt_bytes(fh.read())
    except FileNotFoundError as exc:
        raise StorageError("The stored file is missing.") from exc


def delete(relative: str) -> None:
    if not relative:
        return
    try:
        _full_path(relative).unlink(missing_ok=True)
    except StorageError:
        pass
