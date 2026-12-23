"""L3: language files, country from evidence, number and date formats, yellow marks, choosing the country."""

import json

import pytest

from apps.documents import country as place
from apps.documents import extraction as ex
from apps.documents import formats, jobs, rules
from apps.documents.models import Document, DocumentStatus, EmailMessage, Extraction, OCRResult, SourceFile, TextMethod
from apps.documents.reading.layout import analyse_text

from .test_extraction import import_samples
from .test_reading import api, fake_ocr, storage_dir  # noqa: F401  (fixtures)

GERMAN = """Hoffmann Elektrotechnik GmbH (SAMPLE)
Lindenweg 8, 50667 Köln, Deutschland
USt-IdNr.: DE 123 456 788
Rechnungsnummer: RE-2026-0412
Rechnungsdatum: 05.12.2026
Fälligkeitsdatum: 19.12.2026
Rechnungsempfänger:
Müller Gastronomie GmbH (SAMPLE)
Nettobetrag    1.657,00 €
zzgl. MwSt. 19 %    314,83 €
Gesamtbetrag    1.971,83 €
"""

AUSTRIAN = GERMAN.replace("50667 Köln, Deutschland", "1060 Wien, Österreich").replace(
    "USt-IdNr.: DE 123 456 788", "UID-Nr.: ATU12345676"
)

ENGLISH_FROM_GERMANY = """Rheintal Sensorik GmbH (SAMPLE)
Am Hafen 7, 68159 Mannheim, Germany
VAT ID: DE273645199
Invoice no.: RS-26-1184
Date: 9 December 2026
Bill to:
Northgate Automation B.V. (SAMPLE)
Net amount    EUR 1,105.00
VAT 19%    EUR 209.95
Total amount    EUR 1,314.95
"""

CANADA_UNCLEAR_DATE = """Prairie Peak Property Services Ltd. (SAMPLE)
88 Example Street SW, Calgary, AB T2P 1J9
GST Registration: 827364519RT0001
Invoice No.: PPS-2291
Invoice Date: 05/12/2026
Customer:
Bow River Dental Clinic (SAMPLE)
Subtotal    $585.00
GST (5%)    $29.25
Balance Due    $614.25
"""


def pages(text: str) -> list[dict]:
    return [{"page_number": 1, "text": text, "layout": analyse_text(text), "words": []}]


# --- Numbers, dates, currency ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,dec,expected",
    [
        ("1.234,56", ",", 1234.56),
        ("1,234.56", ".", 1234.56),
        ("1,08,300.00", ".", 108300.0),  # Indian lakh grouping
        ("234,88", ".", 234.88),  # a lone comma before 2 digits is a decimal comma (was 23488 before L3)
        ("1.234", ",", 1234.0),
        ("1.234", ".", 1.23),  # amounts keep 2 decimals; such numbers are marked when the style is unsure
        ("(12,50)", ",", -12.5),
        ("1'234.50", ".", 1234.5),
    ],
)
def test_numbers_in_country_styles(raw, dec, expected):
    assert formats.to_number(raw, dec) == expected


def test_amounts_in_text():
    assert ex.parse_amount("1.971,83 €", ",") == 1971.83
    assert ex.parse_amount("zzgl. MwSt. 19 % 314,83 €", ",") == 314.83  # the rate is not the amount
    assert ex.parse_amount("₹ 1,083.00") == 1083.0 and ex.parse_amount("Rs. 1,083/-") == 1083.0


def test_decimal_style_from_document_then_country():
    assert formats.choose_decimal("Netto 201,40 €\nMwSt 30,69 €\nDatum 05.12.2026", None) == (",", False)
    assert formats.choose_decimal("Total 1,234.50", None) == (".", False)
    assert formats.choose_decimal("Total 1.234", ",")  # the country's decimal mark == (",", False)
    assert formats.choose_decimal("Total 1.234", None) == (".", True)  # could be read two ways: marked


@pytest.mark.parametrize(
    "text,order,expected",
    [
        ("05.12.2026", "DMY", ("2026-12-05", False)),
        ("13/04/2026", "unclear", ("2026-04-13", False)),
        ("03/04/2026", "unclear", ("2026-04-03", True)),
        ("03/04/2026", "MDY", ("2026-03-04", False)),
        ("04/04/2026", "unclear", ("2026-04-04", False)),  # same either way
        ("5. Dezember 2026", "DMY", ("2026-12-05", False)),
        ("3. März 2026", "DMY", ("2026-03-03", False)),
        ("Dec 5, 2026", "MDY", ("2026-12-05", False)),
        ("28 November 2026", "DMY", ("2026-11-28", False)),
        ("2026-12-05", "unclear", ("2026-12-05", False)),
    ],
)
def test_dates(text, order, expected):
    assert formats.read_date(text, order) == expected


def test_currency_never_guessed_from_a_dollar_alone():
    assert formats.find_currency("Total $10.00", "CA") == ("CAD", None)
    code, why = formats.find_currency("Total $10.00", None)
    assert code is None and "'$'" in why
    assert formats.find_currency("Summe 10,00 €", None) == ("EUR", None)
    assert formats.find_currency("Total GBP 10.00 or EUR 12.00", "GB")[0] is None
    assert formats.find_currency("Total 10.00", "IN") == ("INR", None)  # nothing printed: the country's currency


# --- Country and language ---------------------------------------------------------------------------


def test_country_from_evidence_not_language():
    lines = GERMAN.splitlines()
    assert place.detect_country(lines, 6)["country"] == "DE"
    assert place.detect_country(AUSTRIAN.splitlines(), 6)["country"] == "AT"  # German language, Austria
    assert place.detect_country(ENGLISH_FROM_GERMANY.splitlines(), 5)["country"] == "DE"  # English language
    only_words = ["Rechnung", "Vielen Dank für Ihren Auftrag", "Bitte überweisen Sie den Betrag"]
    result = place.detect_country(only_words, None)
    assert result["country"] is None and result["unsure"]  # German words alone decide nothing


def test_language_is_a_hint():
    assert place.detect_language(GERMAN) == "de"
    assert place.detect_language(ENGLISH_FROM_GERMANY) == "en"
    assert place.detect_language("12,50 2026-12-05") is None


# --- Whole documents ---------------------------------------------------------------------------------


def test_german_invoice_values_and_originals():
    data, about = ex.extract_all(pages(GERMAN))
    assert data["number"] == "RE-2026-0412"
    assert data["date"] == "2026-12-05" and data["due_date"] == "2026-12-19"
    assert data["taxable_value"] == 1657.0 and data["total"] == 1971.83
    assert data["currency"] == "EUR" and data["buyer_name"] == "Müller Gastronomie GmbH (SAMPLE)"
    assert about["country"] == "DE" and about["language"] == "de" and about["decimal_mark"] == ","
    assert about["originals"]["number"] == {"label": "Rechnungsnummer", "value": "RE-2026-0412"}
    assert about["originals"]["total"]["value"] == "1.971,83 €"  # as printed, not translated
    assert about["uncertain"] == {}
    assert ex.checks(data, about["country"]) == []  # no GST check on a German invoice


def test_english_invoice_from_germany():
    data, about = ex.extract_all(pages(ENGLISH_FROM_GERMANY))
    assert about["country"] == "DE" and about["language"] == "en"
    assert data["total"] == 1314.95 and data["taxable_value"] == 1105.0 and data["date"] == "2026-12-09"


def test_canadian_date_is_marked_and_country_choice_changes_it():
    data, about = ex.extract_all(pages(CANADA_UNCLEAR_DATE))
    assert about["country"] == "CA" and data["currency"] == "CAD"
    assert data["date"] == "2026-12-05" and "day/month" in about["uncertain"]["date"]
    data_us, about_us = ex.extract_all(pages(CANADA_UNCLEAR_DATE), country="US")
    assert data_us["date"] == "2026-05-12" and about_us["country_reasons"][0] == "chosen by you"
    assert data_us["currency"] == "USD"


def test_unknown_country_is_marked():
    _, about = ex.extract_all(pages("Invoice\nInvoice No.: 77\nDate: 03/04/2026\nTotal  $12.00\n"))
    assert about["country"] is None
    assert set(about["uncertain"]) >= {"country", "currency", "date"}


def test_indian_invoice_unchanged(user):
    doc = import_samples(user)["sample-purchase-invoice.pdf"]
    doc.refresh_from_db()
    assert doc.country == "IN" and doc.language == "en" and doc.country_confidence > 0.5
    assert doc.extraction.data["currency"] == "INR" and doc.extraction.uncertain == {}
    assert "GSTIN" in " ".join(doc.country_reasons)


# --- Rule files --------------------------------------------------------------------------------------


def test_rule_files_load_and_bad_files_stop_clearly(tmp_path):
    loaded = rules.get()
    assert {"en", "de"} <= {lang.code for lang in loaded.languages}
    assert {"IN", "DE", "GB", "CA", "AT"} <= set(loaded.countries)
    (tmp_path / "languages").mkdir()
    (tmp_path / "countries").mkdir()
    (tmp_path / "languages" / "xx.json").write_text(json.dumps({"language": "xx", "fields": {"nonsense": ["a"]}}))
    with pytest.raises(rules.RulesError, match="Unknown field"):
        rules.load(tmp_path)
    (tmp_path / "languages" / "xx.json").write_text("{not json")
    with pytest.raises(rules.RulesError, match="could not be read"):
        rules.load(tmp_path)


# --- Saving, choosing the country, older documents ----------------------------------------------------


def text_document(user, text: str) -> Document:
    email = EmailMessage.objects.create(user=user, provider_message_id=f"t{EmailMessage.objects.count()}")
    source = SourceFile.objects.create(
        user=user,
        email_message=email,
        part_id="TEXT",
        kind="email_body",
        filename="email.txt",
        mime_type="text/plain",
        size_bytes=len(text),
        sha256=f"{EmailMessage.objects.count():064d}",
        storage_path="none",
    )
    doc = Document.objects.create(
        user=user, source_file=source, status=DocumentStatus.READING, text_method=TextMethod.EMAIL_TEXT
    )
    OCRResult.objects.create(
        document=doc, page_number=1, method=TextMethod.EMAIL_TEXT, text=text, layout=analyse_text(text)
    )
    jobs.extract_fields(doc)
    doc.refresh_from_db()
    return doc


def test_saved_with_document_and_shown_in_api(api, user):  # noqa: F811
    doc = text_document(user, GERMAN)
    assert (doc.language, doc.country, doc.country_by_user) == ("de", "DE", False)
    body = api.get(f"/api/v1/documents/{doc.pk}/extraction/").json()
    assert body["country"] == "DE" and body["language"] == "de"
    assert body["originals"]["number"]["label"] == "Rechnungsnummer"
    assert {"code": "AT", "name": "Austria"} in body["country_choices"]
    assert api.get(f"/api/v1/documents/{doc.pk}/").json()["country"] == "DE"


def test_user_chooses_country(api, user, other_user):  # noqa: F811
    from rest_framework.test import APIClient

    doc = text_document(user, CANADA_UNCLEAR_DATE)
    url = f"/api/v1/documents/{doc.pk}/country/"
    assert api.put(url, {"country": "XX"}, format="json").status_code == 400
    bob = APIClient()
    bob.force_authenticate(other_user)
    assert bob.put(url, {"country": "US"}, format="json").status_code == 404  # only your own documents

    body = api.put(url, {"country": "us"}, format="json").json()
    assert body["country"] == "US" and body["country_by_user"] and body["data"]["date"] == "2026-05-12"
    assert "date" not in body["uncertain"]
    jobs.extract_fields(Document.objects.get(pk=doc.pk))  # reading again keeps the user's choice
    assert Document.objects.get(pk=doc.pk).country == "US"

    body = api.put(url, {"country": ""}, format="json").json()  # back to "not sure"
    assert body["country"] == "CA" and not body["country_by_user"]  # detected again from the evidence


def test_unsure_documents_are_not_bulk_approved(api, user):  # noqa: F811
    doc = text_document(user, CANADA_UNCLEAR_DATE)
    Extraction.objects.filter(document=doc).update(warnings=[])
    assert api.post("/api/v1/documents/approve/", {"ids": [str(doc.pk)]}, format="json").json() == {"approved": 0}


def test_describe_existing_keeps_values_and_approval(user):
    from django.core.management import call_command
    from django.utils import timezone

    doc = text_document(user, GERMAN)
    Extraction.objects.filter(document=doc).update(
        data={**doc.extraction.data, "number": "MY-FIX"}, edited=True, approved_at=timezone.now(), originals={}
    )
    Document.objects.filter(pk=doc.pk).update(country="", language="", status=DocumentStatus.APPROVED)
    call_command("describe_documents")
    doc.refresh_from_db()
    assert doc.country == "DE" and doc.language == "de" and doc.status == DocumentStatus.APPROVED
    assert doc.extraction.data["number"] == "MY-FIX" and doc.extraction.approved_at is not None
    assert doc.extraction.originals["number"]["value"] == "RE-2026-0412"


# --- By-language OCR (German letters on German pages) ---------------------------------------------


@pytest.mark.parametrize(
    "today,multilingual,conf,expected",
    [
        ("Burobedarf", "Bürobedarf", 1.0, "Bürobedarf"),
        ("HauptstraBe", "Hauptstraße_", 1.0, "Hauptstraße"),  # punctuation stays as read today
        ("Munchen,", "München", 1.0, "München,"),
        ("neutralweis", "neutralweiß", 1.0, "neutralweiß"),
        ("Subtotal", "Subtotai", 1.0, "Subtotal"),  # a different word: never used
        ("MwSt.", "MwŠt.", 1.0, "MwSt."),  # foreign letters never added
        ("Munchen", "München", 0.3, "Munchen"),  # not sure enough
        ("RT0001", "RTO001", 1.0, "RT0001"),
    ],
)
def test_accent_upgrade(today, multilingual, conf, expected):
    from apps.documents.reading.ocr_multilingual import accent_upgrade

    assert accent_upgrade(today, multilingual, conf) == expected


def _engine(words, readings):
    import numpy as np

    from apps.documents.reading.ocr_multilingual import ByLanguageEngine

    class Base:
        def read(self, images):
            return [words]

    engine = object.__new__(ByLanguageEngine)
    engine.base, engine._np = Base(), np
    engine._reco = lambda crops: [(r, 0.99) for r in readings[: len(crops)]]
    return engine


def test_by_language_engine_rereads_only_german_pages():
    from PIL import Image

    from apps.documents.reading import Word

    page = [Image.new("RGB", (200, 200), "white")]
    english = [
        Word(t, (0.1, 0.1, 0.3, 0.12)) for t in "Invoice number payment terms thank you for your business are".split()
    ]
    _engine(english, ["äre"] * len(english)).read(page)
    assert [w.text for w in english][-1] == "are"
    german = [
        Word(t, (0.1, 0.1, 0.3, 0.12))
        for t in "Rechnung fur Burobedarf zahlbar innerhalb von vierzehn Tagen ohne Abzug".split()
    ]
    _engine(german, ["Rechnung", "für", "Bürobedarf"] + [w.text for w in german[3:]]).read(page)
    assert [w.text for w in german][:3] == ["Rechnung", "für", "Bürobedarf"]


def test_missing_german_model_falls_back_to_todays_engine(settings, monkeypatch, caplog):
    from apps.documents.reading import ocr, ocr_multilingual

    class Base:
        def __init__(self, *args):
            pass

    def missing(*args, **kwargs):
        raise FileNotFoundError("not downloaded")

    settings.OCR_ENGINE = "by-language"
    monkeypatch.setattr(ocr, "OnnxTrEngine", Base)
    monkeypatch.setattr(ocr_multilingual, "load_reader", missing)
    # (get_engine itself is replaced by a fast fake in these tests; _build is what it calls)
    assert isinstance(ocr._build(), Base)  # reading never downloads; it works as before
    assert "download_ocr_models" in caplog.text
    with pytest.raises(RuntimeError, match="German OCR model"):
        ocr._build(download=True)
    settings.OCR_ENGINE = "current"
    assert isinstance(ocr._build(), Base)
