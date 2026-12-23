import pytest
from django.core.cache import cache
from rest_framework.test import APIClient


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    """API client that behaves like a browser: cookies kept, CSRF enforced."""
    c = APIClient(enforce_csrf_checks=True)
    c.get("/api/v1/auth/csrf/")
    c.credentials(HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value)
    return c


@pytest.fixture
def password():
    return "Str0ng-Passw0rd!"


@pytest.fixture
def user(db, password):
    from apps.accounts.models import User

    return User.objects.create_user(email="alice@example.com", password=password, full_name="Alice Able")


@pytest.fixture
def logged_in(client, user, password):
    res = client.post("/api/v1/auth/login/", {"email": user.email, "password": password}, format="json")
    assert res.status_code == 200
    return client
