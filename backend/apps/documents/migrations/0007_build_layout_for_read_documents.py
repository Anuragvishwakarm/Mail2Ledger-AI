"""Documents read before D4 get a layout job (lines, blocks, label/value pairs, tables)."""

from django.db import migrations
from django.utils import timezone


def queue_layout(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    ProcessingJob = apps.get_model("documents", "ProcessingJob")
    now = timezone.now()
    ProcessingJob.objects.bulk_create(
        ProcessingJob(document=d, step="layout", run_after=now) for d in Document.objects.filter(status="text_ready")
    )


class Migration(migrations.Migration):
    dependencies = [("documents", "0006_page_layout")]

    operations = [migrations.RunPython(queue_layout, migrations.RunPython.noop)]
