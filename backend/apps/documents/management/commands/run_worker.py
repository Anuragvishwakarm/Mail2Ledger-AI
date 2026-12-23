"""
Background worker: reads imported documents.

    python manage.py run_worker          # keep running (Ctrl+C to stop)
    python manage.py run_worker --once   # run what is waiting now, then stop

Keep it open in its own PowerShell window next to the backend.
"""

import signal
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from apps.documents import auto_import, jobs
from apps.documents.models import JobStatus, ProcessingJob


class Command(BaseCommand):
    help = "Run the background worker that reads imported documents."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process waiting jobs, then exit.")

    def handle(self, *args, once=False, **options):
        self.stopping = False
        signal.signal(signal.SIGINT, self._stop)
        signal.signal(signal.SIGTERM, self._stop)

        try:
            jobs_back, docs_fixed = jobs.recover_on_start()
        except Exception as exc:
            raise CommandError(
                f"The worker cannot reach the database ({type(exc).__name__}). "
                "Is PostgreSQL running and did you run `python manage.py migrate`?"
            ) from exc
        if jobs_back or docs_fixed:
            self.stdout.write(
                f"Put back {jobs_back} unfinished job(s); fixed {docs_fixed} document(s) stuck on Reading."
            )
        waiting = ProcessingJob.objects.filter(status=JobStatus.QUEUED).count()
        self.stdout.write(
            self.style.SUCCESS(f"Worker started. {waiting} job(s) waiting. Keep this window open. (Ctrl+C to stop)")
        )
        last_check = time.monotonic()
        last_auto = 0.0

        done = 0
        while not self.stopping:
            if not once:
                close_old_connections()  # long-running: drop broken or stale DB connections
            try:
                ran = jobs.process_next()
            except Exception as exc:  # database down etc.: wait and try again
                if once:
                    raise
                self.stderr.write(f"Worker error: {type(exc).__name__}. Retrying in 5 seconds.")
                time.sleep(5)
                continue
            if ran:
                done += 1
                self.stdout.write(f"Finished job {done}.")
                continue
            if time.monotonic() - last_check > 300:
                jobs.recover_stuck()
                last_check = time.monotonic()
            if not once and time.monotonic() - last_auto > 60:
                last_auto = time.monotonic()
                try:
                    if auto_import.run_due():
                        self.stdout.write("Checked Gmail for new invoice emails.")
                except Exception as exc:  # never stop the worker for this
                    self.stderr.write(f"Auto-import error: {type(exc).__name__}. Will try again later.")
            if once:
                break
            time.sleep(settings.WORKER_IDLE_SECONDS)
        self.stdout.write(f"Worker stopped. Jobs run: {done}.")

    def _stop(self, *args):
        if self.stopping:
            raise KeyboardInterrupt
        self.stopping = True
        self.stdout.write("Stopping after the current job... (press Ctrl+C again to stop now)")
