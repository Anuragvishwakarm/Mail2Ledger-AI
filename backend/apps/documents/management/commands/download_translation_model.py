"""
L5 (optional): download the offline German -> English translation model once (about 150 MB).

    python manage.py download_translation_model

Downloads TRANSLATION_MODEL_URL, checks its SHA-256 against TRANSLATION_MODEL_SHA256 (from .env), and
unpacks only the translation model files into TRANSLATION_MODEL_DIR. Nothing else is installed or run.
"""

import hashlib
import shutil
import tempfile
import zipfile
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.documents import translation

# Only these files of the .argosmodel zip are used. Its sentence-splitter files (PyTorch pickles) are skipped.
KEEP = ("model/config.json", "model/model.bin", "model/shared_vocabulary.json", "sentencepiece.model", "metadata.json")


class Command(BaseCommand):
    help = "Download the optional offline German -> English translation model (about 150 MB, once)."

    def handle(self, *args, **options):
        target = translation.model_dir("de")
        url, expected = settings.TRANSLATION_MODEL_URL, settings.TRANSLATION_MODEL_SHA256.lower()
        if not url or not expected:
            raise CommandError("Set TRANSLATION_MODEL_URL and TRANSLATION_MODEL_SHA256 in backend\\.env first.")
        target.parent.mkdir(parents=True, exist_ok=True)
        self.stdout.write(f"Downloading the translation model (about 150 MB) into {target} ...")
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            archive = Path(tmp) / "model.zip"
            digest = hashlib.sha256()
            try:
                with requests.get(url, stream=True, timeout=60) as resp:
                    resp.raise_for_status()
                    with archive.open("wb") as out:
                        for chunk in resp.iter_content(1024 * 1024):
                            digest.update(chunk)
                            out.write(chunk)
            except requests.RequestException as exc:
                raise CommandError(f"Download failed: {exc}") from exc
            if digest.hexdigest() != expected:
                raise CommandError(
                    "The downloaded file is not the expected model (SHA-256 differs). Nothing installed."
                )
            unpacked = Path(tmp) / "unpacked"
            with zipfile.ZipFile(archive) as zf:
                for info in zf.infolist():
                    inner = info.filename.split("/", 1)[1] if "/" in info.filename else ""
                    if inner in KEEP:
                        dest = unpacked / inner  # fixed names only: no path from the zip is used as is
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(info) as src, dest.open("wb") as out:
                            shutil.copyfileobj(src, out)
            missing = [k for k in KEEP if not (unpacked / k).exists()]
            if missing:
                raise CommandError(f"The model file is incomplete ({', '.join(missing)} missing). Nothing installed.")
            if target.exists():
                shutil.rmtree(target)
            shutil.move(str(unpacked), str(target))
        state = translation.status("de")
        if state["available"]:
            self.stdout.write(self.style.SUCCESS("Translation model is ready."))
        else:
            self.stdout.write(self.style.WARNING(f"Model saved. {state['reason']}"))
