from django.core.management.base import BaseCommand

from common.crypto import generate_key


class Command(BaseCommand):
    help = "Print a new key for TOKEN_ENCRYPTION_KEYS (does not change any setting)."

    def handle(self, *args, **options):
        self.stdout.write(generate_key())
