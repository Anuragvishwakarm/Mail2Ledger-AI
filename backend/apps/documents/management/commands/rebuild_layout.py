"""
Rebuild the layout (lines, blocks, label/value pairs, tables) of documents already read,
for example after an update improves the layout rules. The invoice values are found
again afterwards; values you corrected on the review screen are kept. The worker does the work.

    python manage.py rebuild_layout
"""

from django.core.management.base import BaseCommand

from apps.documents import jobs
from apps.documents.models import Document, DocumentStatus, JobStep


class Command(BaseCommand):
    help = "Queue a layout job for every document whose text has been read."

    def handle(self, *args, **options):
        docs = Document.objects.filter(
            status__in=[DocumentStatus.TEXT_READY, DocumentStatus.NEEDS_REVIEW, DocumentStatus.APPROVED]
        )
        for doc in docs:
            jobs.enqueue(doc, JobStep.LAYOUT)
        self.stdout.write(self.style.SUCCESS(f"Queued {docs.count()} document(s). The worker will rebuild them."))
