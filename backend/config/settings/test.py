"""Settings for the automated test suite.

Every value (database, keys, Google client, folders) comes from backend/.env, exactly as when
the app runs. Nothing is built in here. Tests make their own test database next to your
database (named test_<your database>) and delete it afterwards. Only test behaviour is set below.
"""

from .base import *  # noqa: F401,F403
from .base import REST_FRAMEWORK

DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # fast tests only
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"  # tests never send real email
REST_FRAMEWORK = {**REST_FRAMEWORK}
