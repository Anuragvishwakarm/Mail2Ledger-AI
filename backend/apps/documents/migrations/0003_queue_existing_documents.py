"""Documents imported in D1 (before the worker existed) get a "read text" job."""

from django.db import migrations
from django.utils import timezone


def queue_waiting(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    ProcessingJob = apps.get_model("documents", "ProcessingJob")
    now = timezone.now()
    ProcessingJob.objects.bulk_create(
        ProcessingJob(document=d, step="extract_text", run_after=now)
        for d in Document.objects.filter(status="waiting", jobs__isnull=True)
    )


class Migration(migrations.Migration):
    dependencies = [("documents", "0002_reading")]

    operations = [migrations.RunPython(queue_waiting, migrations.RunPython.noop)]
