"""Root URL configuration. All API routes are versioned under /api/v1/."""

from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/email-connections/", include("apps.email_connections.urls")),
    path("api/v1/documents/", include("apps.documents.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
