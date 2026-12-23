from django.core.management.base import BaseCommand
from django.db import transaction

from apps.email_connections.models import EmailConnection, OAuthState
from common import crypto


class Command(BaseCommand):
    help = "Re-encrypt stored tokens with the first key in TOKEN_ENCRYPTION_KEYS."

    def handle(self, *args, **options):
        count = 0
        with transaction.atomic():
            for conn in EmailConnection.objects.select_for_update().exclude(encrypted_refresh_token=""):
                conn.encrypted_access_token = crypto.rotate(conn.encrypted_access_token)
                conn.encrypted_refresh_token = crypto.rotate(conn.encrypted_refresh_token)
                conn.save(update_fields=["encrypted_access_token", "encrypted_refresh_token"])
                count += 1
            OAuthState.objects.all().delete()
        self.stdout.write(self.style.SUCCESS(f"Re-encrypted {count} connection(s)."))
