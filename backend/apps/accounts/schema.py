"""Tells Swagger how CookieJWTAuthentication works (cookie or Bearer header)."""

from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme


class CookieJWTScheme(SimpleJWTScheme):
    target_class = "apps.accounts.authentication.CookieJWTAuthentication"
    name = "jwtAuth"
