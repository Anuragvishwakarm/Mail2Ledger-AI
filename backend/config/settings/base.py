"""
Base settings shared by every environment.

All secrets and environment-specific values come from environment variables
(or a local, git-ignored backend/.env file). Nothing secret is hardcoded here.
"""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")
# Every setting below comes from backend/.env (see .env.example); there are no built-in values.
# A missing name stops Django with "Set the <NAME> environment variable".
# Run `python check_env.py` to list any names your .env is missing.


def _folder(name: str) -> Path:
    """A folder from .env. A relative path (e.g. data/documents) is inside the backend folder."""
    path = Path(env(name))
    return path if path.is_absolute() else BASE_DIR / path


SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")

# Public URL of the Next.js frontend. Used for password-reset links, CSRF
# trusted origins and (from Milestone 3) the post-OAuth redirect.
FRONTEND_URL = env("FRONTEND_URL").rstrip("/")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "apps.accounts",
    "apps.email_connections",
    "apps.documents",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ATOMIC_REQUESTS"] = True

AUTH_USER_MODEL = "accounts.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

PASSWORD_RESET_TIMEOUT = 60 * 60  # 1 hour

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Email (password reset) -------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")
EMAIL_HOST = env("EMAIL_HOST")
EMAIL_PORT = env.int("EMAIL_PORT")
EMAIL_HOST_USER = env("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS")

# --- Cookies and CSRF ---------------------------------------------------------
# Auth tokens live in httpOnly cookies. The CSRF cookie must stay readable by
# the frontend so it can echo it in the X-CSRFToken header (double submit).
COOKIE_SECURE = env.bool("COOKIE_SECURE")
SESSION_COOKIE_SECURE = COOKIE_SECURE
CSRF_COOKIE_SECURE = COOKIE_SECURE
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS")

AUTH_COOKIES = {
    "ACCESS": "m2l_access",
    "REFRESH": "m2l_refresh",
    # Non-secret marker the Next.js route guard can see on page requests;
    # the real proof of login is always the JWT, checked by the backend.
    "SESSION_FLAG": "m2l_session",
    "REFRESH_PATH": "/api/v1/auth/",
    "SAMESITE": "Lax",
    "SECURE": COOKIE_SECURE,
}

# Number of reverse proxies in front of Django that set X-Forwarded-For
# (e.g. 1 for nginx/Caddy in production). 0 = use the direct client address.
# Never set higher than the real number of proxies: the header is client-controlled.
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT")

# --- REST framework -----------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.accounts.authentication.CookieJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "common.exceptions.api_exception_handler",
    "NUM_PROXIES": TRUSTED_PROXY_COUNT,
    "DEFAULT_THROTTLE_RATES": {
        "login_ip": "5/min",
        "login_email": "5/min",
        "register": "3/min",
        "password_reset": "3/hour",
        "gmail_connect": "20/hour",
        "gmail_messages": "60/min",
        "documents_import": "30/min",
        "documents_export": "20/min",
        "documents_auto_import": "6/min",
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "SIGNING_KEY": env("JWT_SIGNING_KEY") or SECRET_KEY,  # empty in .env = use DJANGO_SECRET_KEY
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Mail2Ledger AI API",
    "DESCRIPTION": "Authentication, email connections and documents read from email.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {"TextMethodEnum": "apps.documents.models.TextMethod"},
}

# --- Google OAuth / Gmail (Milestone 2+) -------------------------------------------
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = env("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = env("GOOGLE_REDIRECT_URI")
# Off until Milestone 6. When True, Connect Gmail also asks for gmail.readonly.
GMAIL_READ_ENABLED = env.bool("GMAIL_READ_ENABLED")
OAUTH_STATE_TTL_SECONDS = 600

# Fernet keys (comma-separated, newest first) used to encrypt OAuth tokens at rest.
# Generate one with: python manage.py generate_encryption_key
TOKEN_ENCRYPTION_KEYS = env.list("TOKEN_ENCRYPTION_KEYS")

# --- Documents (imported email attachments) ------------------------------------
# Files are stored encrypted (same keys as the Gmail tokens) under this folder.
DOCUMENT_STORAGE_DIR = _folder("DOCUMENT_STORAGE_DIR")
DOCUMENT_MAX_FILE_MB = env.int("DOCUMENT_MAX_FILE_MB")
DOCUMENT_MAX_PAGES = env.int("DOCUMENT_MAX_PAGES")
# OCR (D3): OnnxTR running docTR models. Models download once (about 135 MB) into OCR_MODEL_DIR.
OCR_DET_ARCH = env("OCR_DET_ARCH")
OCR_RECO_ARCH = env("OCR_RECO_ARCH")
# L3: "by-language" also reads German letters (ä ö ü ß) on German pages with a second model
# (97 MB, Apache-2.0, chosen in L2). "current" = today's engine only.
OCR_ENGINE = env("OCR_ENGINE")
OCR_MODEL_DIR = _folder("OCR_MODEL_DIR")
OCR_RENDER_DPI = env.int("OCR_RENDER_DPI")
# L5 (optional): offline German -> English translation of item descriptions (extra text, originals kept).
TRANSLATION_ENABLED = env.bool("TRANSLATION_ENABLED")
TRANSLATION_MODEL_DIR = _folder("TRANSLATION_MODEL_DIR")
TRANSLATION_MODEL_URL = env("TRANSLATION_MODEL_URL")
TRANSLATION_MODEL_SHA256 = env("TRANSLATION_MODEL_SHA256")
# Seconds the worker waits when there is no work.
AUTO_IMPORT_EVERY_MINUTES = env.int("AUTO_IMPORT_EVERY_MINUTES")
WORKER_IDLE_SECONDS = env.float("WORKER_IDLE_SECONDS")

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# --- Logging ------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact": {"()": "common.logging.RedactSecretsFilter"}},
    "formatters": {
        "django.server": {"()": "django.utils.log.ServerFormatter", "format": "[{server_time}] {message}", "style": "{"}
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "filters": ["redact"]},
        # The dev server prints request URLs; the OAuth callback URL carries a one-time code.
        "django.server": {"class": "logging.StreamHandler", "formatter": "django.server", "filters": ["redact"]},
    },
    "loggers": {
        "django.server": {"handlers": ["django.server"], "level": "INFO", "propagate": False},
        # PDF/image libraries print document text at DEBUG level: keep them quiet always.
        "pdfminer": {"level": "WARNING"},
        "pdfplumber": {"level": "WARNING"},
        "PIL": {"level": "WARNING"},
        "onnxtr": {"level": "WARNING"},
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL")},
}
