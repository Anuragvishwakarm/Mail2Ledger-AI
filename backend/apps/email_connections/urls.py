from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("", views.EmailConnectionViewSet, basename="email-connection")

urlpatterns = [
    path("gmail/connect/", views.GmailConnectView.as_view(), name="gmail-connect"),
    path("gmail/callback/", views.GmailCallbackView.as_view(), name="gmail-callback"),
    *router.urls,
]
