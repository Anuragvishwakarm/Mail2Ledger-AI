"""
Business rules for email connections. Views call these functions; these
functions call providers through the registry. No Google code here.
"""

import base64
import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db.models import Count, Q

from common import crypto
from common.request import client_ip

from . import token_manager
from .models import HOLDS_CREDENTIALS, ConnectionEvent, ConnectionStatus, EmailConnection, OAuthState
from .providers.base import ProviderError
from .providers.registry import get_provider

logger = logging.getLogger(__name__)


class ProviderNotConfigured(Exception):
    pass


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)  # 86 chars, within RFC 7636's 43-128
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _client_meta(request):
    if request is None:
        return {}
    return {
        "ip_address": client_ip(request),
        "user_agent": (request.META.get("HTTP_USER_AGENT") or "")[:255],
    }


def record_event(user, event_type, connection=None, email="", detail="", request=None):
    ConnectionEvent.objects.create(
        user=user,
        connection=connection,
        event_type=event_type,
        email_address=email or (connection.email_address if connection else ""),
        detail=detail[:255],
        **_client_meta(request),
    )


# --- Connect ----------------------------------------------------------------------


@dataclass
class ConnectStart:
    authorization_url: str
    state: str


def start_connect(user, provider_name: str = "gmail", connection: EmailConnection | None = None) -> ConnectStart:
    provider = get_provider(provider_name)
    if not provider.is_configured():
        raise ProviderNotConfigured(
            "Google sign-in is not set up yet. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to backend/.env "
            "and restart the backend."
        )
    try:
        crypto.get_fernet()
    except ImproperlyConfigured as exc:
        raise ProviderNotConfigured(
            "Token encryption is not set up yet. Run `python manage.py generate_encryption_key`, put the value in "
            "TOKEN_ENCRYPTION_KEYS in backend/.env and restart the backend."
        ) from exc

    OAuthState.objects.filter(expires_at__lt=datetime.now(UTC)).delete()

    state = secrets.token_urlsafe(32)
    verifier, challenge = _pkce_pair()
    OAuthState.objects.create(
        user=user,
        provider=provider_name,
        state_hash=_hash(state),
        encrypted_code_verifier=crypto.encrypt(verifier),
        connection=connection,
        expires_at=datetime.now(UTC) + timedelta(seconds=settings.OAUTH_STATE_TTL_SECONDS),
    )
    url = provider.build_authorization_url(
        state=state, code_challenge=challenge, login_hint=connection.email_address if connection else None
    )
    return ConnectStart(authorization_url=url, state=state)


@dataclass
class CallbackResult:
    code: str  # connected | reconnected | already_connected | denied | scope_missing | invalid_state | ...
    connection: EmailConnection | None = None


def complete_callback(*, state: str, code: str, error: str, browser_state: str, request=None) -> CallbackResult:
    """Handle Google's redirect back to us. Never raises: always returns a result code."""
    if not state:
        return CallbackResult("invalid_state")

    with transaction.atomic():
        row = (
            OAuthState.objects.select_for_update(of=("self",))
            .select_related("user", "connection")
            .filter(state_hash=_hash(state))
            .first()
        )
        if row is None:
            return CallbackResult("invalid_state")
        row.delete()  # single use, whatever happens next

    user, target = row.user, row.connection
    if row.expires_at < datetime.now(UTC):
        return CallbackResult("invalid_state")
    # The state must come back to the same browser that started the flow.
    if not browser_state or not secrets.compare_digest(browser_state, state):
        logger.warning("OAuth callback state did not match the browser cookie (user %s)", user.pk)
        return CallbackResult("invalid_state")

    if error:
        if error == "access_denied":
            return CallbackResult("denied")
        record_event(user, ConnectionEvent.EventType.CONNECT_FAILED, detail=f"Google error: {error}", request=request)
        return CallbackResult("failed")
    if not code:
        return CallbackResult("failed")

    provider = get_provider(row.provider)
    try:
        tokens = provider.exchange_code(code, crypto.decrypt(row.encrypted_code_verifier))
        identity = provider.identify(tokens)
    except (ProviderError, crypto.DecryptionError) as exc:
        logger.warning("OAuth code exchange failed for user %s: %s", user.pk, exc)
        record_event(user, ConnectionEvent.EventType.CONNECT_FAILED, detail=str(exc), request=request)
        return CallbackResult("failed")

    missing = sorted(set(provider.required_scopes()) - set(tokens.scopes))
    if missing:
        # The user unticked a permission on Google's screen. Do not keep a partial grant.
        provider.revoke(tokens.refresh_token or tokens.access_token)
        record_event(
            user,
            ConnectionEvent.EventType.CONNECT_FAILED,
            email=identity.email,
            detail="Required permission not granted",
            request=request,
        )
        return CallbackResult("scope_missing")

    if target is not None and target.provider_account_id != identity.account_id:
        provider.revoke(tokens.refresh_token or tokens.access_token)
        return CallbackResult("account_mismatch", target)

    with transaction.atomic():
        connection = (
            EmailConnection.objects.select_for_update()
            .filter(user=user, provider=row.provider, provider_account_id=identity.account_id)
            .first()
        )
        now = datetime.now(UTC)
        if connection is None:
            result_code = "connected"
            connection = EmailConnection(
                user=user, provider=row.provider, provider_account_id=identity.account_id, connected_at=now
            )
        elif connection.connection_status == ConnectionStatus.CONNECTED and target is None:
            result_code = "already_connected"
        else:
            result_code = "reconnected"
            connection.connected_at = now

        connection.email_address = identity.email
        token_manager.store_tokens(connection, tokens)
        if not connection.encrypted_refresh_token:
            connection.connection_status = ConnectionStatus.AUTHORIZATION_REQUIRED
            connection.last_error = "Google did not provide offline access. Please reconnect."
        else:
            connection.connection_status = ConnectionStatus.CONNECTED
            connection.last_error = ""
        connection.last_successful_sync = now
        connection.save()

    if result_code != "already_connected":
        event = (
            ConnectionEvent.EventType.CONNECTED if result_code == "connected" else ConnectionEvent.EventType.RECONNECTED
        )
        record_event(user, event, connection=connection, request=request)
    logger.info("Connection %s for user %s: %s", connection.pk, user.pk, result_code)
    return CallbackResult(result_code, connection)


# --- Status, refresh, disconnect ----------------------------------------------------


def refresh_connection(connection: EmailConnection, *, force: bool) -> EmailConnection:
    return token_manager.refresh_now(connection.pk, force=force)


def disconnect(connection: EmailConnection, request=None) -> None:
    """
    Revoke at Google (unless another Mail2Ledger user still uses the same Google
    account, because Google's grant is shared), wipe local tokens, mark disconnected.
    Local wipe happens even if Google cannot be reached.
    """
    revoked_remote = False
    with transaction.atomic():
        connection = EmailConnection.objects.select_for_update().get(pk=connection.pk)
        refresh_token = crypto.decrypt(connection.encrypted_refresh_token) if connection.has_credentials else ""
        access_token = crypto.decrypt(connection.encrypted_access_token) if connection.encrypted_access_token else ""
        shared = (
            EmailConnection.objects.filter(
                provider=connection.provider,
                provider_account_id=connection.provider_account_id,
                connection_status__in=HOLDS_CREDENTIALS,
            )
            .exclude(pk=connection.pk)
            .exists()
        )
        connection.wipe_tokens()
        connection.connection_status = ConnectionStatus.DISCONNECTED
        connection.last_error = ""
        connection.save()

    token = refresh_token or access_token
    if token and not shared:
        revoked_remote = get_provider(connection.provider).revoke(token)
    detail = "Revoked at Google" if revoked_remote else ("Kept Google grant (shared account)" if shared else "")
    record_event(
        connection.user, ConnectionEvent.EventType.DISCONNECTED, connection=connection, detail=detail, request=request
    )


def summary(user) -> dict:
    counts = EmailConnection.objects.filter(user=user).aggregate(
        total=Count("id", filter=~Q(connection_status=ConnectionStatus.DISCONNECTED)),
        active=Count("id", filter=Q(connection_status=ConnectionStatus.CONNECTED)),
        failed=Count(
            "id",
            filter=Q(
                connection_status__in=[
                    ConnectionStatus.AUTHORIZATION_REQUIRED,
                    ConnectionStatus.TOKEN_EXPIRED,
                    ConnectionStatus.ACCESS_REVOKED,
                    ConnectionStatus.CONNECTION_FAILED,
                ]
            ),
        ),
    )
    recent = ConnectionEvent.objects.filter(user=user)[:10]
    return {**counts, "recent_events": recent}


# --- Gmail message preview (read-only) ------------------------------------------------


def call_gmail(connection: EmailConnection, fn):
    """
    Run fn(GmailClient) with a valid access token: refresh once on 401, and turn
    permission problems into ConnectionUnavailable so the user is told to reconnect.
    Other modules (e.g. documents) use this as their only door into Gmail.
    """
    from .providers.gmail.client import GmailClient, GmailScopeMissing, GmailUnauthorized

    if connection.provider != "gmail":
        raise token_manager.ConnectionUnavailable("unsupported_provider", "Only Gmail is supported for now.")
    if connection.connection_status == ConnectionStatus.DISCONNECTED:
        raise token_manager.ConnectionUnavailable(ConnectionStatus.DISCONNECTED, "This account is disconnected.")
    if token_manager.missing_scopes(connection):
        _mark(connection, ConnectionStatus.AUTHORIZATION_REQUIRED, "Gmail read access is needed. Please reconnect.")
        raise token_manager.ConnectionUnavailable(
            ConnectionStatus.AUTHORIZATION_REQUIRED, "Please allow Gmail read access for this account."
        )

    access_token = token_manager.get_valid_access_token(connection)
    try:
        try:
            result = fn(GmailClient(access_token))
        except GmailUnauthorized:
            # Token may have been revoked or expired early: refresh once and retry.
            connection = token_manager.refresh_now(connection.pk, force=True)
            access_token = token_manager.get_valid_access_token(connection)
            result = fn(GmailClient(access_token))
    except GmailScopeMissing as exc:
        _mark(connection, ConnectionStatus.AUTHORIZATION_REQUIRED, str(exc))
        raise token_manager.ConnectionUnavailable(ConnectionStatus.AUTHORIZATION_REQUIRED, str(exc)) from exc
    except GmailUnauthorized as exc:
        _mark(connection, ConnectionStatus.CONNECTION_FAILED, "Gmail keeps rejecting access. Please reconnect.")
        raise token_manager.ConnectionUnavailable(ConnectionStatus.CONNECTION_FAILED, str(exc)) from exc

    EmailConnection.objects.filter(pk=connection.pk).update(last_successful_sync=datetime.now(UTC))
    return result


def list_messages(connection: EmailConnection, *, page_size: int, page_token: str | None, query: str) -> dict:
    """
    One page of message summaries, fetched live from Gmail and never stored.
    Raises token_manager.ConnectionUnavailable when the user must act first.
    """
    page = call_gmail(
        connection, lambda client: client.list_messages(page_size=page_size, page_token=page_token, query=query)
    )
    return {
        "results": [m.as_dict() for m in page.messages],
        "next_page_token": page.next_page_token,
        "result_size_estimate": page.result_size_estimate,
    }


def _mark(connection: EmailConnection, status: str, message: str) -> None:
    EmailConnection.objects.filter(pk=connection.pk).update(connection_status=status, last_error=message[:500])
    connection.connection_status = status
    connection.last_error = message[:500]
