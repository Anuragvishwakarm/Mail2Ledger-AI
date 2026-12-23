"""
Once after an update (L3, L4): add language, country, original labels, yellow marks, tax ID checks and
the possible-duplicate flag to documents that were read before. Values, your corrections and
approvals are not changed.

    python manage.py describe_documents
"""

from django.core.management.base import BaseCommand

from apps.documents import jobs
from apps.documents.models import Document


class Command(BaseCommand):
    help = "Add language, country, tax ID checks and duplicate flags to older documents (values are not changed)."

    def handle(self, *args, **options):
        done = 0
        for document in Document.objects.filter(extraction__isnull=False).iterator():
            if jobs.describe_existing(document):
                done += 1
        self.stdout.write(self.style.SUCCESS(f"Updated {done} document(s). Values and approvals were not changed."))
