from django.contrib import admin

from .models import Document, EmailMessage, SourceFile


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "status", "document_type", "created_at")
    list_filter = ("status", "document_type")
    readonly_fields = [f.name for f in Document._meta.fields]


@admin.register(SourceFile)
class SourceFileAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "kind", "size_bytes", "created_at")
    exclude = ("storage_path",)
    readonly_fields = ("user", "email_message", "part_id", "kind", "filename", "mime_type", "size_bytes", "sha256")


@admin.register(EmailMessage)
class EmailMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "account_email", "received_at", "created_at")
    readonly_fields = [f.name for f in EmailMessage._meta.fields]
