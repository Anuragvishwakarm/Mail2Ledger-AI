"""
Checks that the answer key is correct and consistent, and that the metric and tax ID
functions work. No Django, no database, no OCR models needed.

Run:  python -m pytest evaluation/tests -q -p no:django
"""

import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import evaluate
import proposed_rules as pr
import taxid_checks as t

KEY = json.loads((HERE / "samples" / "answer_key.json").read_text(encoding="utf-8"))
KINDS = {"digital_pdf", "scan_jpg", "scan_pdf", "photo_jpg"}
ISO_CURRENCIES = {"INR", "EUR", "GBP", "CAD", "USD"}


# --- Answer key ----------------------------------------------------------------------------


def test_every_file_exists_and_every_sample_is_in_the_key():
    on_disk = {
        p.relative_to(HERE / "samples").as_posix()
        for p in (HERE / "samples").rglob("*")
        if p.suffix.lower() in (".pdf", ".jpg") and p.is_file()
    }
    assert on_disk == set(KEY)


def test_planned_countries_and_versions_are_covered():
    groups = {(e["country"], e["kind"]) for e in KEY.values()}
    for country in ("IN", "DE", "GB", "CA", "FR"):
        assert (country, "digital_pdf") in groups or country == "IN"
        assert any(c == country and k != "digital_pdf" for c, k in groups), country
    assert {e["language"] for e in KEY.values()} >= {"en", "de", "fr"}
    assert {e.get("region") for e in KEY.values() if e["country"] == "CA"} >= {
        "BC",
        "ON",
    }


@pytest.mark.parametrize("name", sorted(KEY))
def test_entry_shape(name):
    e = KEY[name]
    assert e["kind"] in KINDS
    assert e["currency"] in ISO_CURRENCIES
    assert set(e["purpose"]) <= {"ocr", "extraction"}
    if e["twin"]:
        assert KEY[e["twin"]]["kind"] == "digital_pdf"
        assert KEY[e["twin"]]["fields"] == e["fields"], (
            "a scan must have the same answers as its twin"
        )
    if e["country"] == "FR":
        assert e["purpose"] == ["ocr"], "French is for the OCR test only"
    if e["kind"] == "digital_pdf" and e["country"] != "IN":
        assert "extraction" in e["purpose"] or e["country"] == "FR"


@pytest.mark.parametrize("name", sorted(KEY))
def test_amounts_add_up(name):
    e = KEY[name]
    f = e["fields"]
    taxes = round(sum(x["amount"] for x in e["tax_lines"]), 2)
    if f.get("subtotal", {}).get("value") is not None:
        assert round(f["subtotal"]["value"] + taxes, 2) == pytest.approx(
            f["total"]["value"], abs=0.01
        )
    for line in e["tax_lines"]:
        if line.get("rate") is not None and line.get("base") is not None:
            # commercial rounding (half up), e.g. 19 % of 161,50 = 30,685 -> 30,69
            tax = (
                Decimal(str(line["base"])) * Decimal(str(line["rate"])) / 100
            ).quantize(Decimal("0.01"), ROUND_HALF_UP)
            assert float(tax) == pytest.approx(line["amount"], abs=0.001)
    items = e.get("line_items")
    if items:
        for it in items:
            assert round(it["qty"] * it["unit_price"], 2) == pytest.approx(
                it["amount"], abs=0.01
            )
        gross = any(
            x.get("included") for x in e["tax_lines"]
        )  # prices include the tax (L4)
        assert round(sum(it["amount"] for it in items), 2) == pytest.approx(
            f["total" if gross else "subtotal"]["value"], abs=0.01
        )
        # each tax line's base is the sum of the items at that rate
        for line in e["tax_lines"]:
            if line.get("rate") is not None:
                base = sum(
                    it["amount"] for it in items if it["tax_rate"] == line["rate"]
                )
                if (
                    all("tax_rate" in it for it in items)
                    and len({it["tax_rate"] for it in items}) > 1
                ):
                    assert round(base, 2) == pytest.approx(line["base"], abs=0.01)


@pytest.mark.parametrize("name", sorted(KEY))
def test_dates_and_printed_values(name):
    for field in ("date", "due_date", "service_date"):
        v = KEY[name]["fields"].get(field)
        if v and v.get("value"):
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", v["value"])


def test_tax_ids_in_new_samples_pass_format_and_checksum():
    for name, e in KEY.items():
        for side in ("seller_tax_id", "buyer_tax_id"):
            v = e["fields"].get(side) or {}
            if not v.get("value"):
                continue
            result = t.check(v["type"], v["value"])
            assert result["format"], (name, v)
            assert result["official"] == "not_checked"
            # Indian samples too, since the L1 rework. One Austrian number is wrong on purpose (see its note).
            assert result["checksum"] is v.get("checksum_expected", True), (name, v)


def test_values_are_kept_in_the_original_language():
    de = KEY["de/de-rechnung.pdf"]
    assert de["fields"]["number"]["original_label"] == "Rechnungsnummer"
    assert de["fields"]["total"]["printed"] == "234,88 €"
    assert "Bürobedarf" in de["fields"]["seller_name"]["value"]


# --- Tax ID rules --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "id_type,value,fmt,checksum",
    [
        ("IN_GSTIN", "27AAKFS9876Q1ZT", True, True),
        ("IN_GSTIN", "27AAKFS9876Q1Z2", True, False),
        ("IN_GSTIN", "27AAKFS9876Q1X2", False, None),  # 14th must be Z
        (
            "IN_GSTIN",
            "27AAKXS9876Q1ZT",
            False,
            None,
        ),  # X (4th PAN letter) is not a PAN holder type
        ("IN_GSTIN", "99AAKFS9876Q1Z", False, None),  # too short
        ("DE_VAT", "DE815472932", True, True),
        ("DE_VAT", "DE 815 472 933", True, False),
        ("DE_VAT", "DE015472932", False, None),  # first digit may not be 0
        ("DE_VAT", "815472932", False, None),  # DE prefix required
        ("GB_VAT", "GB482917318", True, True),
        ("GB_VAT", "GB 482 9173 18", True, True),
        ("GB_VAT", "GB482917319", True, False),
        ("GB_VAT", "GB482917318001", True, True),  # branch
        ("GB_VAT", "GBGD123", True, True),  # government department, no check digit
        ("GB_VAT", "GBGD600", False, None),
        ("CA_BN", "718452931RT0001", True, True),
        ("CA_BN", "718452931", True, True),
        ("CA_BN", "718452932RT0001", True, False),
        ("CA_BN", "718452931XX0001", False, None),
        ("FR_VAT", "FR44732829320", True, True),
        ("FR_VAT", "FR45732829320", True, False),
    ],
)
def test_tax_id_rules(id_type, value, fmt, checksum):
    r = t.check(id_type, value)
    assert r["format"] is fmt
    assert r["checksum"] is checksum
    assert r["official"] == "not_checked"


def test_gstin_check_character_example():
    assert t.gstin_check_char("27AAKFS9876Q1Z") == "T"


def test_matches_python_stdnum_when_installed():
    stdnum = pytest.importorskip("stdnum")  # dev tool only; skipped if not installed
    del stdnum
    import random

    from stdnum.ca import bn
    from stdnum.de import vat as de
    from stdnum.gb import vat as gb

    rnd = random.Random(7)
    for _ in range(3000):
        s = str(rnd.randint(100_000_000, 999_999_999))
        assert t.check_de_vat("DE" + s)["checksum"] == de.is_valid("DE" + s)
        assert bool(t.check_gb_vat("GB" + s)["checksum"]) == gb.is_valid("GB" + s)
        assert t.check_ca_bn(s)["checksum"] == bn.is_valid(s)


# --- Metrics -------------------------------------------------------------------------------


def test_cer():
    assert evaluate.cer("Rechnung 2026", "Rechnung 2026") == 0
    assert evaluate.cer("abcd", "abed") == pytest.approx(0.25)
    assert evaluate.cer("a  b\n c", "a b c") == 0  # spaces and lines do not count
    assert evaluate.cer("", "") == 0


def test_word_recall_counts_repeats_and_ignores_punctuation():
    assert evaluate.word_recall(
        "Total: 10,00 € Total", "Total 10,00 €"
    ) == pytest.approx(3 / 4)
    assert evaluate.word_recall("München Straße", "Munchen Straße") == pytest.approx(
        0.5
    )


def test_accent_recall():
    assert (
        evaluate.accent_recall("Bürobedarf GmbH München", "Burobedarf GmbH München")
        == 0.5
    )
    assert evaluate.accent_recall("Invoice total", "Invoice") is None


def test_must_read_hits_ignore_spaces():
    assert evaluate.must_read_hits(
        ["234,88", "DE815472932"], "Summe 234, 88 DE 815472932"
    ) == [
        "234,88",
        "DE815472932",
    ]


def test_score_and_causes():
    expected = KEY["india/sample-purchase-invoice.pdf"]
    app_output = {
        "number": "SST/2026-27/0418",
        "date": "2026-12-05",
        "seller_name": "Sunrise Stationery Traders (SAMPLE)",
        "seller_gstin": "27AAKFS9876Q1ZT",
        "buyer_gstin": None,
        "taxable_value": 16200,
        "total": 18366.004,
        "currency": "INR",
        "cgst": 1083,
        "sgst": 1083,
        "line_items": [{}, {}, {}],
    }
    s = evaluate.score(expected, evaluate.from_app(app_output))
    assert s["key_fields"]["number"]["ok"] and s["key_fields"]["total"]["ok"]
    assert all(v["ok"] for v in s["tax_lines"].values())
    assert s["line_items"]["count"]["ok"] and s["currency"]["currency"]["ok"]
    assert s["tax_ids"]["seller_tax_id"]["checksum"] is True
    assert not s["tax_ids"]["buyer_tax_id"]["ok"]
    # cause: fails on the digital twin too -> rules; works on the twin -> OCR
    scan = {"key_fields": {"total": {"ok": False}, "date": {"ok": False}}}
    twin = {"key_fields": {"total": {"ok": True}, "date": {"ok": False}}}
    assert evaluate.attribute(scan, twin, "scan_jpg") == {
        "key_fields.total": "ocr",
        "key_fields.date": "rules",
    }
    assert evaluate.attribute(scan, None, "digital_pdf") == {
        "key_fields.total": "rules",
        "key_fields.date": "rules",
    }


def test_names_need_correct_accents():
    assert evaluate.same_name("Schäfer & Söhne KG", "Schäfer & Söhne KG")
    assert not evaluate.same_name("Schäfer & Söhne KG", "Schafer & Sohne KG")


def test_heldout_and_twins():
    assert any(e.get("heldout") for e in KEY.values())
    for e in KEY.values():
        if e["kind"] != "digital_pdf":
            assert e["twin"], (
                "every scan/photo needs a digital twin so OCR errors can be told apart"
            )


# --- Proposed rules (experiment) ---------------------------------------------------------------


@pytest.mark.parametrize(
    "text,dec,expected",
    [
        ("Gesamtbetrag 1.234,56 €", ",", [1234.56]),
        ("Total (GBP) £1,234.56", ".", [1234.56]),
        ("zzgl. MwSt. 19 % auf 161,50 € 30,69 €", ",", [161.5, 30.69]),
        ("Rechnungsdatum 05.12.2026 Betrag 12,00", ",", [12.0]),
    ],
)
def test_amounts_follow_the_document_number_format(text, dec, expected):
    assert pr.amounts_in(text, dec) == expected


def test_decimal_style_is_decided_per_document():
    assert pr.decimal_style("Netto 201,40 €\nMwSt 30,69 €\nDatum 05.12.2026") == ","
    assert pr.decimal_style("Subtotal 1,650.00\nHST 214.50") == "."


@pytest.mark.parametrize(
    "text,expected",
    [
        ("05.12.2026", "2026-12-05"),
        ("05/12/2026", "2026-12-05"),
        ("2026-12-05", "2026-12-05"),
        ("Dec 5 2026", "2026-12-05"),
        ("5. Dez. 2026", "2026-12-05"),
    ],
)
def test_dates(text, expected):
    assert pr.parse_date(text) == expected


def _page(*lines):
    return [{"layout": {"lines": [{"text": t} for t in lines]}}]


def test_dollar_alone_does_not_decide_the_currency():
    d = pr.extract(_page("Acme Ltd", "Invoice No: A-1", "Total $10.00"))
    assert d["currency"] is None and any("$" in w for w in d["warnings"])
    d = pr.extract(_page("Acme Ltd", "GST/HST No: 718452931 RT0001", "Total $10.00"))
    assert d["currency"] == "CAD" and d["country"] == "CA"


def test_country_never_from_language_alone():
    d = pr.extract(_page("Muster GmbH", "Rechnungsnummer: R-1", "Gesamtbetrag 10,00"))
    assert d["country"] is None  # German words, but no tax ID, currency code or address


def test_original_values_are_kept():
    d = pr.extract(
        _page(
            "Muster GmbH RECHNUNG",
            "Rechnungsnummer: RE-2026/7",
            "zzgl. MwSt. 19 % auf 100,00 € 19,00 €",
        )
    )
    assert d["number"] == "RE-2026/7"
    assert d["tax_lines"][0]["original"] == "zzgl. MwSt. 19 % auf 100,00 € 19,00 €"
    assert d["tax_lines"][0]["type"] == "VAT" and d["tax_lines"][0]["name"] == "MwSt"


# --- L2: OCR engines, language detection, benchmark ------------------------------------------

import language_detect
import ocr_benchmark
import ocr_engines


def test_plain_forms_cover_how_the_current_reader_writes_umlauts():
    assert {"Strasse", "StraBe"} <= ocr_engines.plain_forms("Straße")
    assert ocr_engines.plain_forms("München") == {"Munchen"}


@pytest.mark.parametrize(
    "current,multilingual,conf,expected",
    [
        ("Burobedarf", "Bürobedarf", 1.0, "Bürobedarf"),
        ("HauptstraBe", "Hauptstraße", 0.99, "Hauptstraße"),
        ("Total", "Total", 1.0, "Total"),
        (
            "Subtotal",
            "Subtotai",
            1.0,
            "Subtotal",
        ),  # a different word: keep the current reading
        ("Item", "Itern", 1.0, "Item"),
        ("Munchen", "München", 0.3, "Munchen"),  # not sure enough
        (
            "facture",
            "facturé",
            1.0,
            "facture",
        ),  # French accents are read well today: not touched
        ("RT0001", "RTO001", 1.0, "RT0001"),
        ("neutralweis", "neutralweiß", 1.0, "neutralweiß"),  # ß read as one s
        (
            "HauptstraBe",
            "Hauptstraße_",
            1.0,
            "Hauptstraße",
        ),  # punctuation stays as read today
        ("Munchen,", "München", 1.0, "München,"),
        ("MwSt.", "MwŠt.", 1.0, "MwSt."),  # foreign accents never added
        ("USt-IdNr.:", "USt-ldŃr.:", 1.0, "USt-IdNr.:"),
        ("MwSt.", "Mwst.", 1.0, "MwSt."),  # case-only change: not an umlaut
    ],
)
def test_accent_upgrade_only_adds_umlauts(current, multilingual, conf, expected):
    assert ocr_engines.accent_upgrade(current, multilingual, conf) == expected


class _Word:
    def __init__(self, text):
        self.text, self.box, self.confidence = text, (0.1, 0.1, 0.3, 0.12), 0.99


class _Base:
    def __init__(self, words):
        self.words = words

    def read(self, images):
        return [self.words]


def _combined(words, readings):
    import numpy as np
    from PIL import Image

    engine = object.__new__(ocr_engines.CombinedEngine)
    engine.base, engine._np, engine.upgrades, engine.rejected = _Base(words), np, [], []
    engine._reco = lambda crops: [(r, 1.0) for r in readings[: len(crops)]]
    return engine, [Image.new("RGB", (200, 200), "white")]


def test_combined_engine_needs_several_upgrades_per_document():
    words = [_Word("are"), _Word("Total")]
    engine, images = _combined(words, ["äre", "Total"])
    engine.read(images)
    assert [w.text for w in words] == [
        "are",
        "Total",
    ] and engine.rejected  # one stray candidate: not used
    words = [_Word("Schafer"), _Word("Sohne"), _Word("Munchen"), _Word("123,45")]
    engine, images = _combined(words, ["Schäfer", "Söhne", "München"])
    engine.read(images)
    assert [w.text for w in words] == ["Schäfer", "Söhne", "München", "123,45"]


def test_by_language_engine_rereads_only_german_pages():
    import numpy as np
    from PIL import Image

    def run(words, readings):
        engine = object.__new__(ocr_engines.ByLanguageEngine)
        engine.base, engine._np, engine.upgrades, engine.rejected = (
            _Base(words),
            np,
            [],
            [],
        )
        engine._reco = lambda crops: [(r, 1.0) for r in readings[: len(crops)]]
        engine.read([Image.new("RGB", (200, 200), "white")])
        return engine, [w.text for w in words]

    english = [
        "Invoice",
        "number",
        "payment",
        "terms",
        "thank",
        "you",
        "for",
        "your",
        "business",
        "are",
    ]
    engine, texts = run([_Word(t) for t in english], ["äre"] * len(english))
    assert engine.language == "en" and texts == english
    german = [
        "Rechnung",
        "fur",
        "Burobedarf",
        "zahlbar",
        "innerhalb",
        "von",
        "vierzehn",
        "Tagen",
        "ohne",
        "Abzug",
    ]
    readings = ["Rechnung", "für", "Bürobedarf"] + german[3:]
    engine, texts = run([_Word(t) for t in german], readings)
    assert engine.language == "de" and texts[1:3] == ["für", "Bürobedarf"]


def test_language_detection_is_a_hint_for_supported_languages():
    de = "Rechnung Rechnungsdatum Fälligkeitsdatum Beschreibung Menge Einzelpreis Gesamtbetrag zahlbar innerhalb"
    en = "Payment terms 30 days. Thank you for your business."
    assert language_detect.with_langdetect(de) == "de"
    assert language_detect.with_langdetect(en) == "en"
    assert (
        language_detect.with_langdetect("12,50 € 2026-12-05") is None
    )  # numbers only: no guess


def test_benchmark_pass_rule():
    def run(word, accent, fields):
        ocr = {
            "UK": {"char_accuracy": 0.98, "word_accuracy": word, "must_read": [5, 5]},
            "Germany": {
                "char_accuracy": 0.95,
                "word_accuracy": 0.9,
                "accented_word_accuracy": accent,
                "must_read": [5, 5],
            },
        }
        cats = {
            c: [fields, 10]
            for c in ("key_fields", "currency", "tax_lines", "tax_ids", "line_items")
        }
        return {"summary": {"ocr": ocr, "overall": {"app": cats, "proposed": cats}}}

    base = run(0.98, 0.0, 8)
    good = {n: ok for n, ok, _ in ocr_benchmark.verdict(base, run(0.979, 0.9, 8))}
    assert all(good.values())
    bad = {n: ok for n, ok, _ in ocr_benchmark.verdict(base, run(0.95, 0.9, 7))}
    assert not bad["UK: word accuracy not lower"]
    assert not bad["Extraction (proposed rules): key fields not lower"]


def test_short_text_check_shape():
    res = language_detect.short_text_check()
    assert res["langdetect"][1] == len(language_detect.SHORT_TEXTS)
