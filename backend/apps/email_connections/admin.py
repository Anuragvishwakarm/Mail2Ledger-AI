from django.contrib import admin

from .models import ConnectionEvent, EmailConnection


@admin.register(EmailConnection)
class EmailConnectionAdmin(admin.ModelAdmin):
    list_display = ["email_address", "provider", "user", "connection_status", "connected_at"]
    list_filter = ["provider", "connection_status"]
    search_fields = ["email_address", "user__email"]
    # Never show encrypted tokens in the admin.
    exclude = ["encrypted_access_token", "encrypted_refresh_token"]
    readonly_fields = ["provider_account_id", "granted_scopes", "token_expiry", "last_error"]


@admin.register(ConnectionEvent)
class ConnectionEventAdmin(admin.ModelAdmin):
    list_display = ["created_at", "user", "event_type", "email_address"]
    list_filter = ["event_type"]
