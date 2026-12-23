"""
Authentication endpoints (/api/v1/auth/...).

Tokens are never returned in response bodies: they are set as httpOnly
cookies. Responses contain only the public user profile.
"""

import logging

from django.conf import settings
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from common.exceptions import error_response

from .authentication import CSRFProtectedMixin
from .cookies import clear_auth_cookies, set_auth_cookies
from .serializers import (
    DetailSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserSerializer,
)
from .throttles import LoginEmailThrottle, LoginIPThrottle, PasswordResetThrottle, RegisterThrottle

logger = logging.getLogger(__name__)
User = get_user_model()


def revoke_all_sessions(user):
    """Blacklist every refresh token of the user (other devices are logged out)."""
    from django.utils import timezone
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    for token in OutstandingToken.objects.filter(user=user, expires_at__gt=timezone.now()):
        BlacklistedToken.objects.get_or_create(token=token)


class PublicAPIView(CSRFProtectedMixin, APIView):
    """Unauthenticated endpoint that still requires the CSRF header on writes."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CSRFView(PublicAPIView):
    """Sets the csrftoken cookie. The frontend calls this once before any form post."""

    @extend_schema(responses=DetailSerializer)
    def get(self, request):
        return Response({"detail": "CSRF cookie set."})


class RegisterView(PublicAPIView):
    throttle_classes = [RegisterThrottle]

    @extend_schema(request=RegisterSerializer, responses={201: UserSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        logger.info("User registered: id=%s", user.pk)
        response = Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)
        return set_auth_cookies(response, request, RefreshToken.for_user(user))


class LoginView(PublicAPIView):
    throttle_classes = [LoginIPThrottle, LoginEmailThrottle]

    @extend_schema(request=LoginSerializer, responses=UserSerializer)
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        refresh = RefreshToken.for_user(user)
        User.objects.filter(pk=user.pk).update(last_login=refresh.current_time)
        logger.info("User logged in: id=%s", user.pk)
        return set_auth_cookies(Response(UserSerializer(user).data), request, refresh)


class LogoutView(PublicAPIView):
    """Works even when the access token has expired, so logout always succeeds."""

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        raw_refresh = request.COOKIES.get(settings.AUTH_COOKIES["REFRESH"])
        if raw_refresh:
            try:
                RefreshToken(raw_refresh).blacklist()
            except TokenError:
                pass  # already invalid or expired: nothing to revoke
        return clear_auth_cookies(Response(status=status.HTTP_204_NO_CONTENT))


class TokenRefreshCookieView(PublicAPIView):
    @extend_schema(request=None, responses=DetailSerializer)
    def post(self, request):
        raw_refresh = request.COOKIES.get(settings.AUTH_COOKIES["REFRESH"])
        if not raw_refresh:
            return clear_auth_cookies(
                error_response("not_authenticated", "Please log in.", status.HTTP_401_UNAUTHORIZED)
            )
        serializer = TokenRefreshSerializer(data={"refresh": raw_refresh})
        try:
            serializer.is_valid(raise_exception=True)
        except (TokenError, InvalidToken):
            return clear_auth_cookies(
                error_response(
                    "session_expired", "Your session has expired. Please log in again.", status.HTTP_401_UNAUTHORIZED
                )
            )
        new_refresh = RefreshToken(serializer.validated_data["refresh"])
        return set_auth_cookies(Response({"detail": "Session refreshed."}), request, new_refresh)


class MeView(APIView):
    @extend_schema(responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @extend_schema(request=UserSerializer, responses=UserSerializer)
    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class PasswordChangeView(APIView):
    @extend_schema(request=PasswordChangeSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password", "updated_at"])
        update_session_auth_hash(request, request.user)
        revoke_all_sessions(request.user)
        logger.info("Password changed: user id=%s", request.user.pk)
        # Keep this browser logged in with fresh tokens; every other session is ended.
        response = Response(status=status.HTTP_204_NO_CONTENT)
        return set_auth_cookies(response, request, RefreshToken.for_user(request.user))


class PasswordResetRequestView(PublicAPIView):
    throttle_classes = [PasswordResetThrottle]

    @extend_schema(request=PasswordResetRequestSerializer, responses={202: DetailSerializer})
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        user = User.objects.filter(email=email, is_active=True).first()
        if user is not None:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
            send_mail(
                subject="Reset your Mail2Ledger AI password",
                message=(
                    f"Hi {user.full_name},\n\n"
                    f"Use this link to choose a new password. It expires in one hour.\n\n{link}\n\n"
                    "If you did not ask for this, you can ignore this email."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
            )
        # Same answer whether or not the account exists.
        return Response(
            {"detail": "If an account exists for that email, a reset link has been sent."},
            status=status.HTTP_202_ACCEPTED,
        )


class PasswordResetConfirmView(PublicAPIView):
    @extend_schema(request=PasswordResetConfirmSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        revoke_all_sessions(user)
        logger.info("Password reset completed: user id=%s", user.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)
