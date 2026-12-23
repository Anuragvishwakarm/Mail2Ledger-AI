"""Helpers that put JWTs into httpOnly cookies and take them out again."""

from django.conf import settings
from django.middleware.csrf import get_token
from rest_framework_simplejwt.tokens import RefreshToken

CFG = settings.AUTH_COOKIES


def _lifetime(name):
    return int(settings.SIMPLE_JWT[name].total_seconds())


def set_auth_cookies(response, request, refresh: RefreshToken):
    common = {"httponly": True, "secure": CFG["SECURE"], "samesite": CFG["SAMESITE"]}
    refresh_age = _lifetime("REFRESH_TOKEN_LIFETIME")
    response.set_cookie(
        CFG["ACCESS"], str(refresh.access_token), max_age=_lifetime("ACCESS_TOKEN_LIFETIME"), path="/", **common
    )
    response.set_cookie(CFG["REFRESH"], str(refresh), max_age=refresh_age, path=CFG["REFRESH_PATH"], **common)
    response.set_cookie(CFG["SESSION_FLAG"], "1", max_age=refresh_age, path="/", **common)
    # Rotate the CSRF token on login, like Django's own login() does.
    get_token(request)
    return response


def clear_auth_cookies(response):
    response.delete_cookie(CFG["ACCESS"], path="/", samesite=CFG["SAMESITE"])
    response.delete_cookie(CFG["REFRESH"], path=CFG["REFRESH_PATH"], samesite=CFG["SAMESITE"])
    response.delete_cookie(CFG["SESSION_FLAG"], path="/", samesite=CFG["SAMESITE"])
    return response
