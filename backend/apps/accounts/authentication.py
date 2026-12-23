"""
JWT authentication that reads the access token from an httpOnly cookie.

Because browsers attach cookies automatically, every unsafe request
(POST/PUT/PATCH/DELETE) authenticated by cookie must also pass Django's CSRF
check (double-submit: the X-CSRFToken header must match the csrftoken cookie).
Requests that send an explicit "Authorization: Bearer" header (Swagger, scripts)
are not vulnerable to CSRF and skip that check.
"""

from django.conf import settings
from django.middleware.csrf import CsrfViewMiddleware
from rest_framework import exceptions
from rest_framework_simplejwt.authentication import JWTAuthentication


class _CSRFCheck(CsrfViewMiddleware):
    def _reject(self, request, reason):
        return reason


def enforce_csrf(request):
    """Raise PermissionDenied unless the request passes Django's CSRF check."""
    check = _CSRFCheck(lambda req: None)
    check.process_request(request)
    reason = check.process_view(request, None, (), {})
    if reason:
        raise exceptions.PermissionDenied(f"CSRF check failed: {reason}")


class CookieJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            return super().authenticate(request)

        raw_token = request.COOKIES.get(settings.AUTH_COOKIES["ACCESS"])
        if not raw_token:
            return None
        validated = self.get_validated_token(raw_token)
        user = self.get_user(validated)
        enforce_csrf(request)
        return user, validated


class CSRFProtectedMixin:
    """For public (unauthenticated) endpoints that still change state via cookies."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method not in ("GET", "HEAD", "OPTIONS", "TRACE"):
            enforce_csrf(request)
