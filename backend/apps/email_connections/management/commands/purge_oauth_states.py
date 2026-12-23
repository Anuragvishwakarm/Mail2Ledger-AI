from datetime import UTC, datetime

from django.core.management.base import BaseCommand

from apps.email_connections.models import OAuthState


class Command(BaseCommand):
    help = "Delete expired, unused OAuth state rows."

    def handle(self, *args, **options):
        deleted, _ = OAuthState.objects.filter(expires_at__lt=datetime.now(UTC)).delete()
        self.stdout.write(f"Deleted {deleted} expired state(s).")
