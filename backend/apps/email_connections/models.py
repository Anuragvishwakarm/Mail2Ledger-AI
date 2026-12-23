"""
Email connection data.

EmailConnection  one connected mailbox (e.g. a Gmail account) owned by one user.
OAuthState       one in-progress "Connect Gmail" attempt (single use, 10 minutes).
ConnectionEvent  append-only audit trail of connection changes.

OAuth tokens are only ever stored encrypted (see common/crypto.py) and are
never exposed by any serializer.
"""

import uuid

from django.conf import settings
from django.db import models


class Provider(models.TextChoices):
    GMAIL = "gmail", "Gmail"


class ConnectionStatus(models.TextChoices):
    CONNECTED = "connected", "Connected"
    AUTHORIZATION_REQUIRED = "authorization_required", "Authorization required"
    TOKEN_EXPIRED = "token_expired", "Token expired"
    ACCESS_REVOKED = "access_revoked", "Access revoked"
    CONNECTION_FAILED = "connection_failed", "Connection failed"
    DISCONNECTED = "disconnected", "Disconnected"


# Statuses where we still hold credentials for the account.
HOLDS_CREDENTIALS = [
    ConnectionStatus.CONNECTED,
    ConnectionStatus.AUTHORIZATION_REQUIRED,
    ConnectionStatus.TOKEN_EXPIRED,
]


class EmailConnection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_connections")
    provider = models.CharField(max_length=20, choices=Provider.choices, default=Provider.GMAIL)
    # Google's stable account id ("sub"). The email address can change; this cannot.
    provider_account_id = models.CharField(max_length=255)
    email_address = models.EmailField()
    encrypted_access_token = models.TextField(blank=True, default="")
    encrypted_refresh_token = models.TextField(blank=True, default="")
    token_expiry = models.DateTimeField(null=True, blank=True)
    granted_scopes = models.JSONField(default=list, blank=True)
    connection_status = models.CharField(
        max_length=30, choices=ConnectionStatus.choices, default=ConnectionStatus.CONNECTED
    )
    connected_at = models.DateTimeField()
    last_successful_sync = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-connected_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "provider", "provider_account_id"], name="uniq_connection_per_user_account"
            )
        ]
        indexes = [models.Index(fields=["user", "connection_status"])]

    def __str__(self):
        return f"{self.provider}:{self.email_address} (user {self.user_id})"

    @property
    def has_credentials(self) -> bool:
        return bool(self.encrypted_refresh_token)

    def wipe_tokens(self):
        self.encrypted_access_token = ""
        self.encrypted_refresh_token = ""
        self.token_expiry = None


class OAuthState(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    provider = models.CharField(max_length=20, choices=Provider.choices, default=Provider.GMAIL)
    # SHA-256 of the state value; the raw state is never stored.
    state_hash = models.CharField(max_length=64, unique=True)
    encrypted_code_verifier = models.TextField()
    # Set when the user is reauthorizing an existing connection.
    connection = models.ForeignKey(EmailConnection, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ConnectionEvent(models.Model):
    class EventType(models.TextChoices):
        CONNECTED = "connected", "Connected"
        RECONNECTED = "reconnected", "Reconnected"
        REFRESH_FAILED = "refresh_failed", "Token refresh failed"
        REVOKED_DETECTED = "revoked_detected", "Access revoked at provider"
        CONNECT_FAILED = "connect_failed", "Connection attempt failed"
        DISCONNECTED = "disconnected", "Disconnected"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="connection_events")
    connection = models.ForeignKey(
        EmailConnection, on_delete=models.SET_NULL, null=True, blank=True, related_name="events"
    )
    event_type = models.CharField(max_length=30, choices=EventType.choices)
    email_address = models.EmailField(blank=True, default="")
    detail = models.CharField(max_length=255, blank=True, default="")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
