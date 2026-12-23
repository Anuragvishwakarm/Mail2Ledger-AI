"""Documents read before D5 get a job that finds their invoice values."""

from django.db import migrations
from django.utils import timezone


def queue_extraction(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    ProcessingJob = apps.get_model("documents", "ProcessingJob")
    now = timezone.now()
    ProcessingJob.objects.bulk_create(
        ProcessingJob(document=d, step="extract_fields", run_after=now)
        for d in Document.objects.filter(status="text_ready")
    )


class Migration(migrations.Migration):
    dependencies = [("documents", "0008_extraction")]

    operations = [migrations.RunPython(queue_extraction, migrations.RunPython.noop)]
