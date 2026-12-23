"""Production settings. Refuses to start in an insecure configuration."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403
from .base import (
    COOKIE_SECURE,
    DEBUG,
    FRONTEND_URL,
    GOOGLE_REDIRECT_URI,
    SECRET_KEY,
    TOKEN_ENCRYPTION_KEYS,
    env,
)

if DEBUG:
    raise ImproperlyConfigured("DJANGO_DEBUG must be False in production.")
if not COOKIE_SECURE:
    raise ImproperlyConfigured("COOKIE_SECURE must be True in production.")
if len(SECRET_KEY) < 50 or SECRET_KEY.startswith(("change-me", "dev-", "test-")):
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be a long random production value.")
if not TOKEN_ENCRYPTION_KEYS:
    raise ImproperlyConfigured("TOKEN_ENCRYPTION_KEYS must be set in production.")
if not FRONTEND_URL.startswith("https://") or not GOOGLE_REDIRECT_URI.startswith("https://"):
    raise ImproperlyConfigured("FRONTEND_URL and GOOGLE_REDIRECT_URI must use https in production.")

SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT")
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# Next.js forwards /api/* with Host set to the backend address and the public host in
# X-Forwarded-Host. Django only listens on 127.0.0.1, so that header comes from our proxies.
USE_X_FORWARDED_HOST = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

REDIS_URL = env("REDIS_URL")
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
