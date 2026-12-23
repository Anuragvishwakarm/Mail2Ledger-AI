"""
Read-only shapes sent to the frontend. Token fields are deliberately absent:
they are never declared here, so they can never be serialized.
"""

from rest_framework import serializers

from .models import ConnectionEvent, ConnectionStatus, EmailConnection
from .token_manager import missing_scopes


class EmailConnectionSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()
    provider_label = serializers.CharField(source="get_provider_display", read_only=True)
    missing_scopes = serializers.SerializerMethodField()
    needs_reconnect = serializers.SerializerMethodField()

    class Meta:
        model = EmailConnection
        fields = [
            "id",
            "provider",
            "provider_label",
            "email_address",
            "status",
            "status_label",
            "granted_scopes",
            "missing_scopes",
            "needs_reconnect",
            "connected_at",
            "last_successful_sync",
            "last_error",
        ]
        read_only_fields = fields

    def _effective_status(self, obj) -> str:
        # A "connected" account that lacks a newly required scope (e.g. gmail.readonly
        # from Milestone 6) must be reauthorized before it can be used.
        if obj.connection_status == ConnectionStatus.CONNECTED and missing_scopes(obj):
            return ConnectionStatus.AUTHORIZATION_REQUIRED
        return obj.connection_status

    def get_status(self, obj) -> str:
        return self._effective_status(obj)

    def get_status_label(self, obj) -> str:
        return ConnectionStatus(self._effective_status(obj)).label

    def get_missing_scopes(self, obj) -> list[str]:
        if obj.connection_status == ConnectionStatus.DISCONNECTED:
            return []
        return missing_scopes(obj)

    def get_needs_reconnect(self, obj) -> bool:
        return self._effective_status(obj) in (
            ConnectionStatus.AUTHORIZATION_REQUIRED,
            ConnectionStatus.ACCESS_REVOKED,
            ConnectionStatus.CONNECTION_FAILED,
            ConnectionStatus.DISCONNECTED,
        )


class ConnectionStatusSerializer(serializers.Serializer):
    status = serializers.CharField()
    status_label = serializers.CharField()
    checked_at = serializers.DateTimeField()
    last_error = serializers.CharField(allow_blank=True)


class ConnectRequestSerializer(serializers.Serializer):
    connection_id = serializers.UUIDField(required=False, help_text="Set to reauthorize an existing connection.")


class ConnectResponseSerializer(serializers.Serializer):
    authorization_url = serializers.URLField()


class ConnectionEventSerializer(serializers.ModelSerializer):
    event_label = serializers.CharField(source="get_event_type_display", read_only=True)

    class Meta:
        model = ConnectionEvent
        fields = ["id", "event_type", "event_label", "email_address", "connection", "created_at"]
        read_only_fields = fields


class SummarySerializer(serializers.Serializer):
    total = serializers.IntegerField()
    active = serializers.IntegerField()
    failed = serializers.IntegerField()
    recent_events = ConnectionEventSerializer(many=True)


class MessageQuerySerializer(serializers.Serializer):
    page_size = serializers.IntegerField(min_value=1, max_value=25, default=20)
    page_token = serializers.CharField(max_length=256, required=False, allow_blank=True, default="")
    q = serializers.CharField(max_length=300, required=False, allow_blank=True, default="", trim_whitespace=True)


class MessageSerializer(serializers.Serializer):
    message_id = serializers.CharField()
    thread_id = serializers.CharField()
    sender = serializers.CharField(source="from")
    to = serializers.CharField()
    subject = serializers.CharField()
    received_at = serializers.DateTimeField(allow_null=True)
    snippet = serializers.CharField()
    is_unread = serializers.BooleanField()
    has_attachments = serializers.BooleanField()


class MessagePageSerializer(serializers.Serializer):
    results = MessageSerializer(many=True)
    next_page_token = serializers.CharField(allow_null=True)
    result_size_estimate = serializers.IntegerField()
