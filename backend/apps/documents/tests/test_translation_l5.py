"""L5: optional offline translation of German item descriptions (extra text; originals are kept)."""

import hashlib
import io
import sys
import zipfile

import pytest
import responses
from django.core.management import CommandError, call_command

from apps.documents import jobs, translation
from apps.documents.models import Document, Extraction

from .test_reading import api, fake_ocr, make_doc, run_all, storage_dir  # noqa: F401  (fixtures)
from .test_taxes_l4 import DE_INVOICE, read

pytestmark = pytest.mark.django_db


class FakeTranslator:
    """Stands in for CTranslate2: 'translates' by upper-casing, so tests need no model."""

    calls: list = []

    def translate_batch(self, batch, **kwargs):
        FakeTranslator.calls.append(batch)

        class Result:
            def __init__(self, tokens):
                self.hypotheses = [tokens]

        return [Result(tokens) for tokens in batch]


class FakePieces:
    def encode(self, text, out_type=str):
        return [text]

    def decode(self, tokens):
        return "EN: " + tokens[0].replace("m²", "m2")


@pytest.fixture
def fake_model(monkeypatch):
    FakeTranslator.calls = []
    monkeypatch.setattr(translation, "status", lambda language="de": {"available": True, "reason": ""})
    monkeypatch.setattr(translation, "_model", lambda language: (FakeTranslator(), FakePieces()))


def german_doc(user, items):
    doc = read(user, DE_INVOICE, "rechnung.pdf")
    Document.objects.filter(pk=doc.pk).update(language="de")
    Extraction.objects.filter(document=doc).update(
        data={**doc.extraction.data, "line_items": [{"description": d, "amount": 1.0} for d in items]}
    )
    return doc


def test_german_descriptions_get_english_text_and_originals_stay(user, api, fake_model):  # noqa: F811
    doc = german_doc(user, ["Bremsbeläge (Satz)", "Papier 80 g/m²", "4711"])
    jobs.translate_items(doc)
    found = Extraction.objects.get(document=doc)
    assert found.translations["texts"] == {
        "Bremsbeläge (Satz)": "EN: Bremsbeläge (Satz)",
        "Papier 80 g/m²": "EN: Papier 80 g/m2",
    }  # "4711" has no words: not sent to the model
    assert [i["description"] for i in found.data["line_items"]] == ["Bremsbeläge (Satz)", "Papier 80 g/m²", "4711"]
    body = api.get(f"/api/v1/documents/{doc.pk}/extraction/").json()["translation"]
    assert body["available"] is True and body["engine"] == translation.ENGINE
    assert body["numbers_differ"] == ["Papier 80 g/m²"]  # m² -> m2: the review screen warns


def test_only_item_descriptions_are_sent_to_the_model(user, fake_model):
    doc = german_doc(user, ["Montage"])
    jobs.translate_items(doc)
    sent = [t for batch in FakeTranslator.calls for t in batch]
    assert sent == [["Montage"]]  # never the number, names, tax IDs, dates or amounts


def test_edited_description_is_translated_on_save(user, api, fake_model):  # noqa: F811
    doc = german_doc(user, ["Montage"])
    jobs.translate_items(doc)
    url = f"/api/v1/documents/{doc.pk}/extraction/"
    data = api.get(url).json()["data"]
    data["line_items"] = [{"description": "Fahrradschlauch", "amount": 8.9}]
    body = api.put(url, {"data": data}, format="json").json()
    assert body["translation"]["texts"] == {"Fahrradschlauch": "EN: Fahrradschlauch"}


def test_other_languages_and_switched_off(user, api, settings, fake_model):  # noqa: F811
    doc = german_doc(user, ["Montage"])
    Document.objects.filter(pk=doc.pk).update(language="en")
    jobs.translate_items(doc)
    assert Extraction.objects.get(document=doc).translations == {}
    assert api.get(f"/api/v1/documents/{doc.pk}/extraction/").json()["translation"] is None


def test_status_explains_what_is_missing(settings, tmp_path, monkeypatch):
    settings.TRANSLATION_ENABLED = False
    assert "switched off" in translation.status()["reason"]
    settings.TRANSLATION_ENABLED = True
    monkeypatch.setitem(sys.modules, "ctranslate2", None)  # as if not installed
    assert "pip install -r requirements" in translation.status()["reason"]
    monkeypatch.delitem(sys.modules, "ctranslate2")
    pytest.importorskip("ctranslate2")
    pytest.importorskip("sentencepiece")
    settings.TRANSLATION_MODEL_DIR = tmp_path
    assert "download_translation_model" in translation.status()["reason"]


def test_without_translation_reading_works_as_before(user, settings):
    settings.TRANSLATION_ENABLED = False
    doc = german_doc(user, ["Montage"])
    jobs.translate_items(doc)
    assert Extraction.objects.get(document=doc).translations == {}
    assert translation.translate(["Montage"], "de") == {}


def test_numbers_differ():
    assert translation.numbers_differ("5 x 500 Blatt", "5 x 500 sheets") is False
    assert translation.numbers_differ("80 g/m²", "80 g/m2") is True


# --- Download -----------------------------------------------------------------------------------


def model_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name in ("model/config.json", "model/model.bin", "model/shared_vocabulary.json", "sentencepiece.model"):
            zf.writestr(f"translate-de_en-1_3/{name}", b"x")
        zf.writestr("translate-de_en-1_3/metadata.json", b"{}")
        zf.writestr("translate-de_en-1_3/stanza/de/tokenize/gsd.pt", b"pickle")  # never unpacked
        zf.writestr("../evil.txt", b"no")  # never unpacked
    return buf.getvalue()


@responses.activate
def test_download_checks_the_sha256_and_unpacks_only_model_files(settings, tmp_path):
    data = model_zip()
    settings.TRANSLATION_MODEL_DIR = tmp_path / "tm"
    settings.TRANSLATION_MODEL_URL = "https://models.test/de_en.argosmodel"
    settings.TRANSLATION_MODEL_SHA256 = hashlib.sha256(b"something else").hexdigest()
    responses.add(responses.GET, settings.TRANSLATION_MODEL_URL, body=data)
    with pytest.raises(CommandError, match="SHA-256"):
        call_command("download_translation_model")
    assert not (tmp_path / "tm" / "de_en").exists()

    settings.TRANSLATION_MODEL_SHA256 = hashlib.sha256(data).hexdigest()
    call_command("download_translation_model", stdout=io.StringIO())
    files = sorted(
        p.relative_to(tmp_path / "tm" / "de_en").as_posix() for p in (tmp_path / "tm").rglob("*") if p.is_file()
    )
    assert files == [
        "metadata.json",
        "model/config.json",
        "model/model.bin",
        "model/shared_vocabulary.json",
        "sentencepiece.model",
    ]
    assert not (tmp_path / "evil.txt").exists()


def test_real_model_if_installed():
    """Runs only where the model is installed (python manage.py download_translation_model)."""
    if not translation.status("de")["available"]:
        pytest.skip("translation model not installed")
    out = translation.translate(["Kugelschreiber blau (50 Stück)", "Bremsbeläge (Satz)"], "de")
    assert "50" in out["Kugelschreiber blau (50 Stück)"] and "pen" in out["Kugelschreiber blau (50 Stück)"].lower()
    assert "brake" in out["Bremsbeläge (Satz)"].lower()
