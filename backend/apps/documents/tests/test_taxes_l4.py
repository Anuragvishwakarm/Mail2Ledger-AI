"""L4: tax lines, tax ID checks per country, and possible duplicate transactions."""

import pytest

from apps.documents import duplicates, rules, tax_ids
from apps.documents import extraction as ex
from apps.documents.models import Document, DocumentStatus, Extraction
from apps.documents.rules import RulesError, load_taxes

from .factories import text_pdf
from .test_reading import api, fake_ocr, make_doc, run_all, storage_dir  # noqa: F401  (fixtures)

# --- Tax ID checks (format / check digit / official never checked) ---------------------------

VALID = {
    "IN_GSTIN": "27AABCD1234E1Z8",
    "DE_VAT": "DE815472932",
    "AT_VAT": "ATU12345675",
    "CH_UID": "CHE-100.155.212",
    "GB_VAT": "GB 441 7293 52",
    "CA_BN": "718452931 RT0001",
    "FR_VAT": "FR40303265045",
}


@pytest.mark.parametrize("id_type,value", VALID.items())
def test_valid_tax_ids(id_type, value):
    status = tax_ids.check(value, None)
    assert status["type"] == id_type
    assert status["format"] is True and status["checksum"] is True
    assert status["official"] == "not_checked"
    assert tax_ids.problem("Seller tax ID", status) is None


@pytest.mark.parametrize(
    "value,id_type",
    [
        ("27AABCD1234E1Z5", "IN_GSTIN"),
        ("DE815472933", "DE_VAT"),
        ("ATU12345676", "AT_VAT"),
        ("CHE-100.155.213", "CH_UID"),
        ("GB441729353", "GB_VAT"),
        ("718452932RT0001", "CA_BN"),
        ("FR41303265045", "FR_VAT"),
    ],
)
def test_wrong_check_digit_is_reported(value, id_type):
    status = tax_ids.check(value)
    assert status["type"] == id_type and status["format"] is True and status["checksum"] is False
    assert "check digit is wrong" in tax_ids.problem("Seller tax ID", status)


def test_wrong_format_and_unknown_tax_ids():
    bad_format = tax_ids.check("DE015472932")  # a German number never starts with 0
    assert bad_format["type"] == "DE_VAT" and bad_format["format"] is False and bad_format["checksum"] is None
    assert "right format" in tax_ids.problem("Buyer tax ID", bad_format)
    unknown = tax_ids.check("XY-12")
    assert unknown["type"] is None and "not a tax ID format we know" in tax_ids.problem("Buyer tax ID", unknown)


def test_plain_nine_digits_are_canadian_only_on_canadian_invoices():
    assert tax_ids.identify("718452931", "CA") == "CA_BN"
    assert tax_ids.identify("718452931", "DE") is None
    assert tax_ids.identify("441729352", "GB") == "GB_VAT"


# --- Tax type file -------------------------------------------------------------------------------


def test_tax_types_come_from_the_file():
    codes = [t.code for t in rules.get().taxes.types]
    for code in ("CGST", "SGST", "UTGST", "IGST", "CESS", "VAT", "GST", "HST", "PST", "QST", "OTHER"):
        assert code in codes


def test_broken_tax_file_stops_with_a_clear_message(tmp_path):
    path = tmp_path / "taxes.json"
    path.write_text('{"types": [{"code": "vat tax", "words": ["vat"]}]}', encoding="utf-8")
    with pytest.raises(RulesError, match="capital letters"):
        load_taxes(path)
    path.write_text('{"types": [{"code": "X", "words": ["x"], "indian_field": "vat"}]}', encoding="utf-8")
    with pytest.raises(RulesError, match="indian_field"):
        load_taxes(path)


# --- Tax lines -------------------------------------------------------------------------------------


def lines_of(text_lines, dec="."):
    reader = ex._Reader(dec, False, "DMY")
    return [
        (t["type"], t["rate"], t["base"], t["amount"], t["included"])
        for t in ex._tax_lines(text_lines, reader, rules.get())
    ]


def test_tax_lines_of_several_countries():
    assert lines_of(["zzgl. MwSt. 19 % auf 161,50 €  30,69 €", "zzgl. MwSt. 7 % auf 39,90 € 2,79 €"], ",") == [
        ("VAT", 19.0, 161.5, 30.69, False),
        ("VAT", 7.0, 39.9, 2.79, False),
    ]
    assert lines_of(["zzgl. 20 % USt.  46,32 €"], ",") == [("VAT", 20.0, None, 46.32, False)]
    assert lines_of(["VAT @ 20% on £400.00   £80.00", "GST (5%) $11.73", "QST (9.975%) $23.39", "HST 13% 214.50"]) == [
        ("VAT", 20.0, 400.0, 80.0, False),
        ("GST", 5.0, None, 11.73, False),
        ("QST", 9.975, None, 23.39, False),
        ("HST", 13.0, None, 214.5, False),
    ]
    assert lines_of(["CGST @ 9% 463.50", "SGST @ 9% 463.50", "IGST 18% 4,140.00"]) == [
        ("CGST", 9.0, None, 463.5, False),
        ("SGST", 9.0, None, 463.5, False),
        ("IGST", 18.0, None, 4140.0, False),
    ]


def test_included_tax_and_lines_that_are_not_tax_amounts():
    assert lines_of(["enthaltene MwSt. 19 %  10,33 €"], ",") == [("VAT", 19.0, None, 10.33, True)]
    assert (
        lines_of(
            [
                "GST/HST No: 718452931RT0001",
                "USt-IdNr.: DE815472932",
                "VAT Reg. No.: GB 441 7293 52",
                "CGST SGST IGST Total",
                "1 VAT consulting 2 120.00 240.00",
                "MwSt-Satz 19 %",
            ],
            ",",
        )
        == []
    )


def test_old_indian_columns_and_tax_lines_stay_in_step():
    data = ex.empty() | {"cgst": 1083.0, "sgst": 1083.0}
    ex.sync_taxes(data, lines_win=False)
    assert [(t["type"], t["amount"]) for t in data["tax_lines"]] == [("CGST", 1083.0), ("SGST", 1083.0)]
    edited = ex.clean(data | {"tax_lines": [{"type": "igst", "rate": "18", "amount": "2166"}]})
    assert edited["igst"] == 2166.0 and edited["cgst"] is None and edited["sgst"] is None
    assert edited["tax_lines"] == [
        {"type": "IGST", "label": None, "rate": 18.0, "base": None, "amount": 2166.0, "included": False}
    ]
    old_client = ex.clean({"cgst": "10", "sgst": "10"})  # no tax_lines sent: built from the columns
    assert [t["type"] for t in old_client["tax_lines"]] == ["CGST", "SGST"]
    assert ex.clean({"tax_lines": [{"type": "WHATEVER", "amount": "5"}]})["tax_lines"][0]["type"] == "OTHER"


def test_tax_id_and_gstin_columns_stay_in_step():
    out = ex.clean({"seller_tax_id": "de 815 472 932", "buyer_gstin": "27AABCD1234E1Z8"})
    assert out["seller_tax_id"] == "DE815472932" and out["seller_gstin"] is None
    assert out["buyer_tax_id"] == "27AABCD1234E1Z8" and out["buyer_gstin"] == "27AABCD1234E1Z8"


# --- Checks -----------------------------------------------------------------------------------------


def vat_invoice(**extra):
    data = ex.empty() | {"number": "1", "date": "2026-12-01", "taxable_value": 100.0, "total": 119.0}
    data["tax_lines"] = [{"type": "VAT", "label": "MwSt 19%", "rate": 19.0, "base": 100.0, "amount": 19.0}]
    return data | extra


def test_sum_and_rate_checks_for_every_country():
    assert ex.checks(vat_invoice(), "DE") == []
    assert ex.checks(vat_invoice(total=129.0), "DE") == ["Net amount + taxes = 119.00, but the total is 129.00."]
    wrong_rate = vat_invoice()
    wrong_rate["tax_lines"][0]["amount"] = 17.0
    wrong_rate["total"] = 117.0
    assert ex.checks(wrong_rate, "DE") == ["VAT 19%: 19% of 100.00 is 19.00, but the tax line says 17.00."]


def test_gross_invoice_with_included_tax_has_no_false_warning():
    data = vat_invoice(taxable_value=55.29, total=65.70)
    data["tax_lines"] = [{"type": "VAT", "rate": 19.0, "base": None, "amount": 10.41, "included": True}]
    data["line_items"] = [{"description": "Montage", "amount": 65.70}]
    assert ex.checks(data, "DE") == []


def test_tax_id_warnings_name_the_country_rule():
    data = vat_invoice(seller_tax_id="DE815472933", buyer_tax_id="DE273604187")
    assert ex.checks(data, "DE") == [
        "Seller tax ID DE815472933 does not look valid (check digit is wrong for a "
        "USt-IdNr. (Germany VAT number)). Please check it."
    ]
    status = ex.tax_id_status(data, "DE")
    assert status["buyer"]["checksum"] is True and status["buyer"]["official"] == "not_checked"


# --- Line items ----------------------------------------------------------------------------------


def test_row_number_is_taken_off_the_description():
    assert ex._without_row_number("1 Visiting cards printing (500 pcs)", 1) == "Visiting cards printing (500 pcs)"
    assert ex._without_row_number("500 Visiting cards", 1) == "500 Visiting cards"  # not the row number
    assert ex._without_row_number("2 x Toner", 1) == "2 x Toner"


def test_item_code_column_is_not_used_as_description():
    table = {
        "header_labels": ["Item", "Description", "Quantity", "Price", "VAT", "Total"],
        "rows": [["P-101", "Business cards, 400gsm", "2", "49.00", "20%", "98.00"]],
    }
    items = ex._items([table], ex._Reader(".", False, "DMY"), rules.get())
    assert items[0]["description"] == "Business cards, 400gsm" and items[0]["amount"] == 98.0


# --- Possible duplicates --------------------------------------------------------------------------

DE_INVOICE = [
    (50, 60, "Muster Handel GmbH (SAMPLE)"),
    (50, 80, "USt-IdNr.: DE815472932"),
    (380, 60, "Rechnungsnummer: RE-2026-0412"),
    (380, 80, "Rechnungsdatum: 05.12.2026"),
    (50, 140, "Rechnungsempfänger: Kunde KG (SAMPLE)"),
    (300, 300, "Nettobetrag 100,00 EUR"),
    (300, 320, "zzgl. MwSt. 19 % 19,00 EUR"),
    (300, 340, "Gesamtbetrag 119,00 EUR"),
]


def read(user, lines, name):
    doc = make_doc(user, text_pdf([lines]), name=name)
    run_all()
    doc.refresh_from_db()
    return doc


def test_same_transaction_in_another_file_is_flagged(user, api):  # noqa: F811
    first = read(user, DE_INVOICE, "rechnung.pdf")
    second = read(user, [*DE_INVOICE, (50, 700, "Kopie")], "rechnung-kopie.pdf")
    other = read(user, [*DE_INVOICE[:7], (300, 340, "Gesamtbetrag 120,00 EUR")], "andere.pdf")
    assert first.extraction.duplicate_of is None
    assert second.extraction.duplicate_of_id == first.pk
    assert other.extraction.duplicate_of is None  # a different total is a different transaction
    assert any("Possible duplicate" in w and "rechnung.pdf" in w for w in second.extraction.warnings)

    body = api.get(f"/api/v1/documents/{second.pk}/extraction/").json()
    assert body["duplicate_of"] == {"id": str(first.pk), "filename": "rechnung.pdf", "status": "needs_review"}
    assert body["tax_ids"]["seller"]["type"] == "DE_VAT" and body["tax_ids"]["seller"]["checksum"] is True
    assert body["data"]["tax_lines"][0]["type"] == "VAT" and body["data"]["tax_lines"][0]["amount"] == 19.0
    listed = {d["id"]: d["summary"]["duplicate"] for d in api.get("/api/v1/documents/").json()["results"]}
    assert listed[str(second.pk)] is True and listed[str(first.pk)] is False

    # Bulk approve never approves a possible duplicate; nothing is deleted or merged.
    ids = [str(first.pk), str(second.pk)]
    api.post("/api/v1/documents/approve/", {"ids": ids}, format="json")
    assert Document.objects.get(pk=second.pk).status == DocumentStatus.NEEDS_REVIEW
    assert Document.objects.count() == 3


def test_fixing_the_number_clears_the_flag_and_deleting_the_original_unlinks(user, api):  # noqa: F811
    first = read(user, DE_INVOICE, "rechnung.pdf")
    second = read(user, [*DE_INVOICE, (50, 700, "Kopie")], "rechnung-kopie.pdf")
    url = f"/api/v1/documents/{second.pk}/extraction/"
    data = api.get(url).json()["data"] | {"number": "RE-2026-0413"}
    saved = api.put(url, {"data": data}, format="json").json()
    assert saved["duplicate_of"] is None and not any("duplicate" in w for w in saved["warnings"])
    data["number"] = "re 2026 0412"  # spaces and case do not hide a duplicate
    assert api.put(url, {"data": data}, format="json").json()["duplicate_of"]["id"] == str(first.pk)
    first.delete()
    assert Extraction.objects.get(document=second).duplicate_of is None


def test_duplicates_are_per_user(user, other_user):  # noqa: F811
    read(user, DE_INVOICE, "rechnung.pdf")
    theirs = read(other_user, [*DE_INVOICE, (50, 700, "Kopie")], "rechnung.pdf")
    assert theirs.extraction.duplicate_of is None


def test_seller_name_is_used_when_a_tax_id_is_missing(user):
    first = read(user, [ln for ln in DE_INVOICE if "USt-IdNr" not in ln[2]], "a.pdf")
    second = read(user, [ln for ln in DE_INVOICE if "USt-IdNr" not in ln[2]] + [(50, 700, "Kopie")], "b.pdf")
    assert duplicates.find_duplicate(second, second.extraction.data) == first
