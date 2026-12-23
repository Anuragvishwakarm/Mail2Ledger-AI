"""
Email connection endpoints (/api/v1/email-connections/...).

Views stay thin: validate input, call services, return JSON. Every query is
scoped to request.user, so another user's connection id answers 404.
"""

from datetime import UTC, datetime

from django.conf import settings
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from common.exceptions import error_response

from . import services
from .models import ConnectionStatus, EmailConnection
from .permissions import IsConnectionOwner
from .providers.base import ProviderError, ProviderTemporaryError
from .providers.gmail.client import GmailRateLimited
from .serializers import (
    ConnectionStatusSerializer,
    ConnectRequestSerializer,
    ConnectResponseSerializer,
    EmailConnectionSerializer,
    MessagePageSerializer,
    MessageQuerySerializer,
    SummarySerializer,
)
from .throttles import GmailConnectThrottle, GmailMessagesThrottle
from .token_manager import ConnectionUnavailable

OAUTH_STATE_COOKIE = "m2l_oauth_state"
OAUTH_COOKIE_PATH = "/api/v1/email-connections/gmail/"


class GmailConnectView(APIView):
    """Start connecting a Gmail account. Returns Google's sign-in URL."""

    throttle_classes = [GmailConnectThrottle]

    @extend_schema(request=ConnectRequestSerializer, responses={200: ConnectResponseSerializer})
    def post(self, request):
        serializer = ConnectRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target = None
        if connection_id := serializer.validated_data.get("connection_id"):
            target = get_object_or_404(EmailConnection, pk=connection_id, user=request.user)
        try:
            start = services.start_connect(request.user, "gmail", connection=target)
        except services.ProviderNotConfigured as exc:
            return error_response("provider_not_configured", str(exc), status.HTTP_503_SERVICE_UNAVAILABLE)

        response = Response({"authorization_url": start.authorization_url})
        # Binds the flow to this browser: the callback must present the same state.
        response.set_cookie(
            OAUTH_STATE_COOKIE,
            start.state,
            max_age=settings.OAUTH_STATE_TTL_SECONDS,
            path=OAUTH_COOKIE_PATH,
            httponly=True,
            secure=settings.AUTH_COOKIES["SECURE"],
            samesite="Lax",
        )
        return response


class GmailCallbackView(APIView):
    """
    Google redirects the browser here. No JWT is needed: the one-time state
    identifies the user. Always ends with a redirect to a fixed frontend page.
    """

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        parameters=[
            OpenApiParameter("code", str),
            OpenApiParameter("state", str),
            OpenApiParameter("error", str),
        ],
        responses={302: None},
    )
    def get(self, request):
        result = services.complete_callback(
            state=request.query_params.get("state", ""),
            code=request.query_params.get("code", ""),
            error=request.query_params.get("error", ""),
            browser_state=request.COOKIES.get(OAUTH_STATE_COOKIE, ""),
            request=request,
        )
        target = f"{settings.FRONTEND_URL}/email-connections?result={result.code}"
        if result.connection is not None:
            target += f"&connection={result.connection.pk}"
        response = HttpResponseRedirect(target)
        response.delete_cookie(OAUTH_STATE_COOKIE, path=OAUTH_COOKIE_PATH, samesite="Lax")
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        return response


class EmailConnectionViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet
):
    serializer_class = EmailConnectionSerializer
    permission_classes = [permissions.IsAuthenticated, IsConnectionOwner]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation only
            return EmailConnection.objects.none()
        qs = EmailConnection.objects.filter(user=self.request.user)
        if self.action == "list" and self.request.query_params.get("include") != "disconnected":
            qs = qs.exclude(connection_status=ConnectionStatus.DISCONNECTED)
        return qs

    @extend_schema(
        parameters=[OpenApiParameter("include", str, enum=["disconnected"], description="Also list disconnected")]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(responses={204: None})
    def destroy(self, request, *args, **kwargs):
        connection = self.get_object()
        if connection.connection_status != ConnectionStatus.DISCONNECTED:
            services.disconnect(connection, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={200: EmailConnectionSerializer})
    @action(detail=True, methods=["post"])
    def refresh(self, request, pk=None):
        connection = self.get_object()
        if connection.connection_status == ConnectionStatus.DISCONNECTED:
            return error_response("disconnected", "This account is disconnected.", status.HTTP_409_CONFLICT)
        connection = services.refresh_connection(connection, force=True)
        data = EmailConnectionSerializer(connection).data
        if connection.connection_status in (ConnectionStatus.ACCESS_REVOKED, ConnectionStatus.AUTHORIZATION_REQUIRED):
            return error_response(
                connection.connection_status,
                connection.last_error or "Please reconnect this account.",
                status.HTTP_409_CONFLICT,
                details={"connection": data},
            )
        return Response(data)

    @extend_schema(responses={200: ConnectionStatusSerializer})
    @action(detail=True, methods=["get"], url_path="status")
    def status_check(self, request, pk=None):
        connection = self.get_object()
        if connection.connection_status != ConnectionStatus.DISCONNECTED:
            connection = services.refresh_connection(connection, force=False)
        return Response(
            {
                "status": connection.connection_status,
                "status_label": connection.get_connection_status_display(),
                "checked_at": datetime.now(UTC),
                "last_error": connection.last_error,
            }
        )

    @extend_schema(parameters=[MessageQuerySerializer], responses={200: MessagePageSerializer})
    @action(detail=True, methods=["get"], throttle_classes=[GmailMessagesThrottle])
    def messages(self, request, pk=None):
        """A limited, read-only page of messages fetched live from Gmail (nothing is stored)."""
        connection = self.get_object()
        params = MessageQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        if connection.connection_status == ConnectionStatus.DISCONNECTED:
            return error_response("disconnected", "This account is disconnected.", status.HTTP_409_CONFLICT)
        try:
            page = services.list_messages(
                connection,
                page_size=params.validated_data["page_size"],
                page_token=params.validated_data["page_token"] or None,
                query=params.validated_data["q"],
            )
        except ConnectionUnavailable as exc:
            return error_response(exc.code, str(exc), status.HTTP_409_CONFLICT)
        except GmailRateLimited as exc:
            return error_response("gmail_rate_limited", str(exc), status.HTTP_429_TOO_MANY_REQUESTS)
        except ProviderTemporaryError:
            return error_response(
                "gmail_unavailable", "Gmail is not responding. Please try again shortly.", status.HTTP_502_BAD_GATEWAY
            )
        except ProviderError as exc:
            return error_response("gmail_error", str(exc), status.HTTP_502_BAD_GATEWAY)
        return Response(MessagePageSerializer(page).data)

    @extend_schema(responses={200: SummarySerializer})
    @action(detail=False, methods=["get"])
    def summary(self, request):
        return Response(SummarySerializer(services.summary(request.user)).data)
