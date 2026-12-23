"""
Document endpoints (/api/v1/documents/...).

Every query is scoped to request.user: another user's document id answers 404.
"""

from datetime import date

from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.email_connections.providers.base import ProviderError, ProviderTemporaryError
from apps.email_connections.providers.gmail.client import GmailRateLimited
from apps.email_connections.throttles import GmailMessagesThrottle
from apps.email_connections.token_manager import ConnectionUnavailable
from common.crypto import DecryptionError
from common.exceptions import error_response
from common.pagination import StandardPagination

from . import auto_import, dashboard, export, services, storage
from .models import Document, Extraction
from .reading import ReadError
from .reading.render import render_page
from .serializers import (
    ApproveManyResultSerializer,
    ApproveManySerializer,
    AutoImportRunSerializer,
    AutoImportSerializer,
    CountryUpdateSerializer,
    DashboardQuerySerializer,
    DashboardSerializer,
    DocumentListQuerySerializer,
    DocumentSerializer,
    ExportQuerySerializer,
    ExtractionSerializer,
    ExtractionUpdateSerializer,
    ImportRequestSerializer,
    ImportResultSerializer,
    MessagePreviewQuerySerializer,
    MessagePreviewSerializer,
    PageSerializer,
)
from .throttles import AutoImportRunThrottle, DocumentExportThrottle, DocumentImportThrottle


def _gmail_error(exc):
    if isinstance(exc, ConnectionUnavailable):
        return error_response(exc.code, str(exc), status.HTTP_409_CONFLICT)
    if isinstance(exc, GmailRateLimited):
        return error_response("gmail_rate_limited", str(exc), status.HTTP_429_TOO_MANY_REQUESTS)
    if isinstance(exc, ProviderTemporaryError):
        return error_response(
            "gmail_unavailable", "Gmail is not responding. Please try again shortly.", status.HTTP_502_BAD_GATEWAY
        )
    return error_response("gmail_error", str(exc), status.HTTP_502_BAD_GATEWAY)


class DocumentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = DocumentSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = StandardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Document.objects.none()
        qs = Document.objects.filter(user=self.request.user).select_related("source_file__email_message", "extraction")
        if self.action == "list":
            params = DocumentListQuerySerializer(data=self.request.query_params)
            params.is_valid(raise_exception=True)
            if s := params.validated_data.get("status"):
                qs = qs.filter(status=s)
            if k := params.validated_data.get("kind"):
                qs = qs.filter(source_file__kind=k)
        return qs

    @extend_schema(parameters=[DocumentListQuerySerializer])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(responses={204: None})
    def destroy(self, request, pk=None):
        services.delete_document(self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def file(self, request, pk=None):
        """Download the original file (decrypted). Always sent as a download, never shown inline."""
        source = self.get_object().source_file
        try:
            data = storage.read(source.storage_path)
        except (storage.StorageError, DecryptionError):
            return error_response("file_unavailable", "The stored file could not be opened.", status.HTTP_410_GONE)
        response = HttpResponse(data, content_type=source.mime_type or "application/octet-stream")
        safe_name = "".join(c if c.isalnum() or c in "._- " else "_" for c in source.filename)[:150] or "document"
        response["Content-Disposition"] = f'attachment; filename="{safe_name}"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "sandbox; default-src 'none'"
        response["Cache-Control"] = "private, no-store"
        return response

    @extend_schema(responses={200: PageSerializer(many=True)})
    @action(detail=True, methods=["get"])
    def text(self, request, pk=None):
        """The text read from each page, with word positions (empty until the worker has read it)."""
        document = self.get_object()
        return Response(PageSerializer(document.pages.all(), many=True).data)

    @extend_schema(responses={(200, "image/png"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"], url_path=r"pages/(?P<page_number>[0-9]{1,4})/image")
    def page_image(self, request, pk=None, page_number=None):
        """One page as a PNG picture, for showing word boxes on screen."""
        source = self.get_object().source_file
        if source.kind == "email_body":
            return error_response("no_page_image", "Email text has no page picture.", status.HTTP_404_NOT_FOUND)
        try:
            png = render_page(storage.read(source.storage_path), source.kind, int(page_number))
        except ReadError as exc:
            return error_response("page_unavailable", str(exc), status.HTTP_404_NOT_FOUND)
        except (storage.StorageError, DecryptionError):
            return error_response("file_unavailable", "The stored file could not be opened.", status.HTTP_410_GONE)
        response = HttpResponse(png, content_type="image/png")
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, max-age=300"
        return response

    @extend_schema(methods=["get"], responses={200: ExtractionSerializer})
    @extend_schema(methods=["put"], request=ExtractionUpdateSerializer, responses={200: ExtractionSerializer})
    @action(detail=True, methods=["get", "put"])
    def extraction(self, request, pk=None):
        """The invoice / receipt values found (GET), or save the user's corrections (PUT, approve=true to approve)."""
        document = self.get_object()
        found = Extraction.objects.filter(document=document).select_related("document").first()
        if found is None:
            return error_response("not_ready", "The values are not found yet.", status.HTTP_404_NOT_FOUND)
        if request.method == "PUT":
            if document.status not in services.REVIEWABLE:
                return error_response("not_reviewable", "This document is being read again.", status.HTTP_409_CONFLICT)
            body = ExtractionUpdateSerializer(data=request.data)
            body.is_valid(raise_exception=True)
            found = services.save_review(document, body.validated_data["data"], body.validated_data["approve"])
            found = Extraction.objects.select_related("document").get(pk=found.pk)
        return Response(ExtractionSerializer(found).data)

    @extend_schema(request=CountryUpdateSerializer, responses={200: ExtractionSerializer})
    @action(detail=True, methods=["put"])
    def country(self, request, pk=None):
        """Choose the invoice's country (or "" for not sure). The values are read again with its rules."""
        document = self.get_object()
        if document.status not in services.REVIEWABLE:
            return error_response("not_reviewable", "This document is being read again.", status.HTTP_409_CONFLICT)
        body = CountryUpdateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        found = services.set_country(document, body.validated_data["country"])
        if found is None:
            return error_response("not_ready", "The values are not found yet.", status.HTTP_404_NOT_FOUND)
        found = Extraction.objects.select_related("document").get(pk=found.pk)
        return Response(ExtractionSerializer(found).data)

    @extend_schema(parameters=[DashboardQuerySerializer], responses={200: DashboardSerializer})
    @action(detail=False, methods=["get"])
    def dashboard(self, request):
        """This month's purchases, sales, GST and top vendors, plus the last 6 months for a chart."""
        params = DashboardQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        month = params.validated_data.get("month")
        day = date.fromisoformat(f"{month}-01") if month else timezone.localdate()
        return Response(dashboard.build(request.user, day))

    @extend_schema(methods=["get"], responses={200: AutoImportSerializer})
    @extend_schema(methods=["put"], request=AutoImportSerializer, responses={200: AutoImportSerializer})
    @action(detail=False, methods=["get", "put"], url_path="auto-import")
    def auto_import_setting(self, request):
        """Auto-import switch: find invoice emails in Gmail and import their files."""
        setting = auto_import.get_setting(request.user)
        if request.method == "PUT":
            body = AutoImportSerializer(setting, data=request.data)
            body.is_valid(raise_exception=True)
            setting = body.save()
        return Response(AutoImportSerializer(setting).data)

    @extend_schema(request=None, responses={200: AutoImportRunSerializer})
    @action(detail=False, methods=["post"], url_path="auto-import/run", throttle_classes=[AutoImportRunThrottle])
    def auto_import_run(self, request):
        """Find invoice emails now (up to 25 new emails per press)."""
        return Response(auto_import.run_for_user(request.user))

    @extend_schema(request=ApproveManySerializer, responses={200: ApproveManyResultSerializer})
    @action(detail=False, methods=["post"], url_path="approve")
    def approve_many(self, request):
        """Approve the chosen documents that need review, with no warnings and nothing marked unsure."""
        body = ApproveManySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return Response({"approved": services.approve_many(request.user, body.validated_data["ids"])})

    @extend_schema(
        parameters=[ExportQuerySerializer],
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    @action(detail=False, methods=["get"], throttle_classes=[DocumentExportThrottle])
    def export(self, request):
        """Download all found values as Excel (two sheets) or CSV (one table)."""
        params = ExportQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        p = params.validated_data
        docs = export.documents_for_export(request.user, p["only_approved"], p.get("document_type"))
        stamp = timezone.localdate().isoformat()
        if p["file"] == "csv":
            body = export.build_csv(docs, p["table"])
            part = {"items": "line-items", "taxes": "tax-lines"}.get(p["table"], "documents")
            name = f"mail2ledger-{part}-{stamp}.csv"
            response = HttpResponse(body, content_type="text/csv; charset=utf-8")
        else:
            body = export.build_xlsx(docs)
            name = f"mail2ledger-export-{stamp}.xlsx"
            response = HttpResponse(
                body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response

    @extend_schema(request=None, responses={200: DocumentSerializer})
    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        """Read a document again: failed ones, or ones stuck on Waiting/Reading for a few minutes."""
        document = self.get_object()
        if not services.can_retry(document):
            return error_response(
                "cannot_retry",
                "This document is still being read. Try again in a few minutes.",
                status.HTTP_409_CONFLICT,
            )
        document = services.retry_document(document)
        return Response(DocumentSerializer(document).data)

    @extend_schema(parameters=[MessagePreviewQuerySerializer], responses={200: MessagePreviewSerializer})
    @action(detail=False, methods=["get"], url_path="email-message", throttle_classes=[GmailMessagesThrottle])
    def email_message(self, request):
        """Attachments and text of one email, to choose what to import. Read live from Gmail."""
        params = MessagePreviewQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        connection = services.get_connection(request.user, params.validated_data["connection_id"])
        if connection is None:
            return error_response("not_found", "Not found.", status.HTTP_404_NOT_FOUND)
        try:
            preview = services.message_preview(request.user, connection, params.validated_data["message_id"])
        except (ConnectionUnavailable, ProviderError) as exc:
            return _gmail_error(exc)
        return Response(MessagePreviewSerializer(preview).data)

    @extend_schema(request=ImportRequestSerializer, responses={200: ImportResultSerializer})
    @action(detail=False, methods=["post"], url_path="import", throttle_classes=[DocumentImportThrottle])
    def import_files(self, request):
        """Download the chosen attachments (and optionally the email text) and save them encrypted."""
        body = ImportRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        connection = services.get_connection(request.user, data["connection_id"])
        if connection is None:
            return error_response("not_found", "Not found.", status.HTTP_404_NOT_FOUND)
        try:
            result = services.import_from_email(
                request.user, connection, data["message_id"], data["part_ids"], data["include_body"]
            )
        except (ConnectionUnavailable, ProviderError) as exc:
            return _gmail_error(exc)
        return Response(ImportResultSerializer(result.as_dict()).data)
