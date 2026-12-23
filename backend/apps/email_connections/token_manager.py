"""
Everything that touches OAuth tokens for a stored connection:
encrypting and saving them, refreshing them safely, and recording the
resulting connection status.
"""

import logging
from datetime import UTC, datetime, timedelta

from django.db import transaction

from common import crypto

from .models import ConnectionEvent, ConnectionStatus, EmailConnection
from .providers.base import ProviderAuthError, ProviderError, ProviderTemporaryError, TokenBundle
from .providers.registry import get_provider

logger = logging.getLogger(__name__)

REFRESH_MARGIN = timedelta(seconds=60)


class ConnectionUnavailable(Exception):
    """The connection cannot be used until the user acts (reconnect/reauthorize)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def store_tokens(connection: EmailConnection, tokens: TokenBundle) -> None:
    """Encrypt and place tokens on the connection (caller saves)."""
    connection.encrypted_access_token = crypto.encrypt(tokens.access_token)
    if tokens.refresh_token:
        # Google only sends a new refresh token sometimes; keep the old one otherwise.
        connection.encrypted_refresh_token = crypto.encrypt(tokens.refresh_token)
    connection.token_expiry = tokens.expires_at
    if tokens.scopes:
        connection.granted_scopes = tokens.scopes


def missing_scopes(connection: EmailConnection) -> list[str]:
    provider = get_provider(connection.provider)
    return sorted(set(provider.required_scopes()) - set(connection.granted_scopes or []))


def _needs_refresh(connection: EmailConnection) -> bool:
    if not connection.encrypted_access_token or connection.token_expiry is None:
        return True
    return connection.token_expiry - REFRESH_MARGIN <= datetime.now(UTC)


def _event(connection, event_type, detail=""):
    ConnectionEvent.objects.create(
        user_id=connection.user_id,
        connection=connection,
        event_type=event_type,
        email_address=connection.email_address,
        detail=detail[:255],
    )


def refresh_now(connection_id, *, force: bool = False) -> EmailConnection:
    """
    Refresh the access token if needed (or always, with force=True).

    Runs under a row lock so two requests can never spend the same refresh
    token at once. Updates connection_status for every outcome.
    """
    with transaction.atomic():
        connection = EmailConnection.objects.select_for_update().get(pk=connection_id)
        if connection.connection_status in (ConnectionStatus.DISCONNECTED, ConnectionStatus.ACCESS_REVOKED):
            return connection
        if not connection.encrypted_refresh_token:
            connection.connection_status = ConnectionStatus.AUTHORIZATION_REQUIRED
            connection.last_error = "No saved Google authorization. Please reconnect."
            connection.save(update_fields=["connection_status", "last_error", "updated_at"])
            return connection
        if not force and not _needs_refresh(connection):
            return connection

        provider = get_provider(connection.provider)
        try:
            tokens = provider.refresh(crypto.decrypt(connection.encrypted_refresh_token))
        except ProviderAuthError:
            connection.wipe_tokens()
            connection.connection_status = ConnectionStatus.ACCESS_REVOKED
            connection.last_error = "Google access was removed or expired. Please reconnect."
            connection.save()
            _event(connection, ConnectionEvent.EventType.REVOKED_DETECTED, "invalid_grant on refresh")
            logger.info("Connection %s: access revoked (invalid_grant)", connection.pk)
            return connection
        except ProviderTemporaryError as exc:
            connection.connection_status = ConnectionStatus.TOKEN_EXPIRED
            connection.last_error = f"Could not refresh access: {exc}"[:500]
            connection.save(update_fields=["connection_status", "last_error", "updated_at"])
            _event(connection, ConnectionEvent.EventType.REFRESH_FAILED, str(exc))
            return connection
        except (ProviderError, crypto.DecryptionError) as exc:
            connection.connection_status = ConnectionStatus.CONNECTION_FAILED
            connection.last_error = str(exc)[:500]
            connection.save(update_fields=["connection_status", "last_error", "updated_at"])
            _event(connection, ConnectionEvent.EventType.REFRESH_FAILED, str(exc))
            return connection

        store_tokens(connection, tokens)
        connection.connection_status = (
            ConnectionStatus.AUTHORIZATION_REQUIRED if missing_scopes(connection) else ConnectionStatus.CONNECTED
        )
        connection.last_error = ""
        connection.last_successful_sync = datetime.now(UTC)
        connection.save()
        return connection


def get_valid_access_token(connection: EmailConnection) -> str:
    """
    Return a usable access token, refreshing first if it is about to expire.
    For future modules (Gmail message listing, monitoring): they call this,
    never the provider directly.
    """
    if _needs_refresh(connection):
        connection = refresh_now(connection.pk)
    if connection.connection_status != ConnectionStatus.CONNECTED:
        raise ConnectionUnavailable(connection.connection_status, connection.last_error or "Connection unavailable.")
    return crypto.decrypt(connection.encrypted_access_token)
