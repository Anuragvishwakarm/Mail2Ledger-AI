"""
Check that everything the worker needs is in place, and show the job queue.

    python manage.py worker_check
"""

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from apps.documents.models import Document, DocumentStatus, JobStatus, ProcessingJob


class Command(BaseCommand):
    help = "Check the worker setup and show waiting, running and failed jobs."

    def ok(self, text):
        self.stdout.write(self.style.SUCCESS(f"  OK    {text}"))

    def bad(self, text, fix):
        self.stdout.write(self.style.ERROR(f"  PROBLEM  {text}"))
        self.stdout.write(f"          Fix: {fix}")

    def handle(self, *args, **options):
        self.stdout.write("Mail2Ledger worker check\n")
        try:
            connection.ensure_connection()
            self.ok("Database connection")
        except Exception as exc:
            self.bad(f"Cannot reach the database ({type(exc).__name__})", "start PostgreSQL, check DATABASE_URL")
            return
        executor = MigrationExecutor(connection)
        if executor.migration_plan(executor.loader.graph.leaf_nodes()):
            self.bad("Database is not up to date", "python manage.py migrate")
        else:
            self.ok("Database is up to date")
        for module, name in (("pdfplumber", "PDF reading"), ("onnxtr", "OCR"), ("openpyxl", "Excel export")):
            try:
                __import__(module)
                self.ok(f"{name} installed")
            except ImportError:
                self.bad(f"{name} is not installed", "pip install -r requirements\\dev.txt")
        models = list((settings.OCR_MODEL_DIR / "models").glob("*.onnx"))
        if models:
            self.ok(f"OCR models downloaded ({len(models)} files)")
        else:
            self.bad("OCR models not downloaded yet", "python manage.py download_ocr_models")

        self.stdout.write("\nJobs")
        for status in (JobStatus.QUEUED, JobStatus.RUNNING, JobStatus.FAILED, JobStatus.DONE):
            self.stdout.write(f"  {status.label:8} {ProcessingJob.objects.filter(status=status).count()}")
        running = ProcessingJob.objects.filter(status=JobStatus.RUNNING)
        for job in running:
            minutes = int((timezone.now() - job.started_at).total_seconds() // 60) if job.started_at else 0
            self.stdout.write(f"  running: job {job.pk} ({job.step}) for {minutes} min on {job.worker or '?'}")
        reading = Document.objects.filter(status=DocumentStatus.READING).count()
        if reading and not running.exists():
            self.bad(
                f"{reading} document(s) show Reading but no worker is running them",
                "start the worker: python manage.py run_worker (it repairs them when it starts)",
            )
        self.stdout.write("\nIf the worker window closes or shows an error, copy the last lines and send them.")
