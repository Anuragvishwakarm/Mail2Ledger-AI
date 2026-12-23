"""Scans read in D2 (before OCR existed) get an OCR job."""

from django.db import migrations
from django.utils import timezone


def queue_ocr(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    ProcessingJob = apps.get_model("documents", "ProcessingJob")
    now = timezone.now()
    ProcessingJob.objects.bulk_create(
        ProcessingJob(document=d, step="ocr", run_after=now)
        for d in Document.objects.filter(text_method="ocr_needed").exclude(jobs__step="ocr")
    )


class Migration(migrations.Migration):
    dependencies = [("documents", "0004_ocr_step")]

    operations = [migrations.RunPython(queue_ocr, migrations.RunPython.noop)]
