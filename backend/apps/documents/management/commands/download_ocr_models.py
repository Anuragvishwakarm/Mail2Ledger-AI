"""
Download the OCR models now (about 135 MB, once; plus 97 MB for German letters when
OCR_ENGINE=by-language), so scanned invoices never wait for a download.

    python manage.py download_ocr_models
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.documents.reading import ReadError, ocr


class Command(BaseCommand):
    help = "Download and test the OCR models."

    def handle(self, *args, **options):
        extra = " + 97 MB for German letters" if settings.OCR_ENGINE == "by-language" else ""
        self.stdout.write(f"Downloading OCR models into {settings.OCR_MODEL_DIR} (about 135 MB{extra}, only once)...")
        try:
            ocr.get_engine(download=True)
        except (ReadError, RuntimeError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS("OCR models are ready."))
