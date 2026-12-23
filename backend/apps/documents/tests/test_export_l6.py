"""L6: Excel / CSV for every country (country, language, tax IDs, tax types, Tax lines sheet)."""

import csv
import io

from openpyxl import load_workbook

from apps.documents import export, rules
from apps.documents.models import Document, Extraction

from .test_reading import api, make_doc, storage_dir  # noqa: F401  (fixtures)
from .test_taxes_l4 import DE_INVOICE, read

OLD_TITLES = [
    "Type", "Number", "Date", "Due date", "Seller", "Seller GSTIN", "Buyer", "Buyer GSTIN", "Place of supply",
    "Currency", "Taxable value", "CGST", "SGST", "IGST", "Cess", "Round off", "Total", "Against invoice",
    "Payment mode", "Payment reference", "Checked", "Warnings", "File", "Email from", "Email subject",
    "Email date", "Document ID",
]  # fmt: skip


def tax(type_, rate, amount, label="", base=None, included=False):
    return {"type": type_, "label": label, "rate": rate, "base": base, "amount": amount, "included": included}


UK = {
    "doc_type": "invoice",
    "number": "UK-5",
    "date": "2026-12-01",
    "seller_name": "Northgate Supplies Ltd (SAMPLE)",
    "seller_tax_id": "GB441729352",
    "buyer_name": "Buyer Ltd",
    "currency": "GBP",
    "taxable_value": 520.0,
    "total": 606.0,
    "tax_lines": [tax("VAT", 20, 80.0, "VAT @ 20% on £400.00", 400.0), tax("VAT", 5, 6.0, "VAT @ 5%", 120.0)],
    "line_items": [{"description": "Desk", "qty": 1, "rate": 400, "amount": 400}],
}
QC = {
    "doc_type": "invoice",
    "number": "QC-5",
    "date": "2026-12-02",
    "seller_name": "Atelier (SAMPLE)",
    "seller_tax_id": "718452931RT0001",
    "currency": "CAD",
    "taxable_value": 200.0,
    "total": 229.95,
    "tax_lines": [tax("GST", 5, 10.0, "TPS / GST 5%"), tax("QST", 9.975, 19.95, "TVQ / QST 9.975%")],
    "line_items": [],
}
AT = {
    "doc_type": "invoice",
    "number": "AT-2026-0931",
    "date": "2026-12-03",
    "seller_name": "Alpenblick (SAMPLE)",
    "seller_tax_id": "ATU12345676",  # wrong check digit on purpose
    "currency": "EUR",
    "taxable_value": 231.6,
    "total": 277.92,
    "tax_lines": [tax("VAT", 20, 46.32, "zzgl. 20 % USt.")],
    "line_items": [],
}
INDIA_BEFORE_L4 = {  # read before L4: no tax_lines, no seller_tax_id, only the Indian columns
    "doc_type": "invoice",
    "number": "SST/0418",
    "date": "2026-12-05",
    "seller_name": "Sunrise (SAMPLE)",
    "seller_gstin": "27AABCD1234E1Z8",
    "currency": "INR",
    "taxable_value": 16200.0,
    "cgst": 1083.0,
    "sgst": 1083.0,
    "total": 18366.0,
    "line_items": [{"description": "A4 Copier Paper", "qty": 10, "rate": 1250, "amount": 12500}],
}


def stored(user, data, country, language, name):
    doc = make_doc(user, name.encode(), name=name)
    Document.objects.filter(pk=doc.pk).update(country=country, language=language, status="needs_review")
    Extraction.objects.create(document=doc, data=data, machine_data=data)
    return doc


def all_docs(user):
    for data, country, lang, name in [
        (UK, "GB", "en", "uk.pdf"),
        (QC, "CA", "fr", "qc.pdf"),
        (AT, "AT", "de", "at.pdf"),
        (INDIA_BEFORE_L4, "IN", "en", "in.pdf"),
    ]:
        stored(user, data, country, lang, name)
    return export.documents_for_export(user)


def sheet(wb, name):
    ws = wb[name]
    header = [c.value for c in ws[1]]
    return header, [dict(zip(header, [c.value for c in r], strict=True)) for r in ws.iter_rows(min_row=2)]


def test_every_old_column_is_kept_in_the_same_order(user):
    titles = [c.title for c in export.document_columns()]
    assert [t for t in titles if t in OLD_TITLES] == OLD_TITLES
    for new in ["Country", "Language", "Seller tax ID", "Seller tax ID check", "Total tax", "Possible duplicate"]:
        assert new in titles


def test_one_column_per_tax_type_from_the_editable_file(user):
    titles = [c.title for c in export.document_columns()]
    for t in rules.get().taxes.types:
        if t.indian_field:
            continue  # CGST / SGST / IGST / Cess keep their old columns (UTGST is in SGST)
        assert ("Other tax" if t.code == "OTHER" else t.code) in titles


def test_documents_sheet_for_every_country(user):
    wb = load_workbook(io.BytesIO(export.build_xlsx(all_docs(user))))
    assert wb.sheetnames == ["Documents", "Line items", "Tax lines"]
    _, rows = sheet(wb, "Documents")
    by = {r["Number"]: r for r in rows}

    uk = by["UK-5"]
    assert (uk["Country"], uk["Language"], uk["Currency"]) == ("GB", "en", "GBP")
    assert uk["VAT"] == 86 and uk["Total tax"] == 86 and uk["CGST"] is None and uk["Seller GSTIN"] is None
    assert uk["Seller tax ID"] == "GB441729352" and uk["Seller tax ID type"].startswith("VAT")
    assert uk["Seller tax ID check"] == "format OK; check digit OK; official register not checked"

    qc = by["QC-5"]
    assert (qc["GST"], qc["QST"], qc["VAT"]) == (10, 19.95, None) and qc["Total tax"] == 29.95
    assert qc["Total"] == 229.95 and qc["Currency"] == "CAD"  # never converted

    at = by["AT-2026-0931"]
    assert at["Seller tax ID check"] == "format OK; check digit wrong; official register not checked"
    assert at["Tax included in prices"] == "No"

    india = by["SST/0418"]  # read before L4: tax lines come from the Indian columns
    assert (india["CGST"], india["SGST"], india["Total tax"]) == (1083, 1083, 2166)
    assert india["Seller GSTIN"] == india["Seller tax ID"] == "27AABCD1234E1Z8"
    assert india["Seller tax ID type"].startswith("GSTIN") and india["Currency"] == "INR"


def test_tax_lines_sheet_keeps_each_rate_apart(user):
    wb = load_workbook(io.BytesIO(export.build_xlsx(all_docs(user))))
    _, rows = sheet(wb, "Tax lines")
    uk = [r for r in rows if r["Number"] == "UK-5"]
    assert [(r["Tax type"], r["Rate %"], r["On amount"], r["Tax amount"]) for r in uk] == [
        ("VAT", 20, 400, 80),
        ("VAT", 5, 120, 6),
    ]
    assert uk[0]["As printed"] == "VAT @ 20% on £400.00" and uk[0]["Currency"] == "GBP"
    assert [r["Tax type"] for r in rows if r["Number"] == "QC-5"] == ["GST", "QST"]
    india = [(r["Tax type"], r["Tax amount"]) for r in rows if r["Number"] == "SST/0418"]
    assert india == [("CGST", 1083), ("SGST", 1083)]
    assert all(r["Tax name"] for r in rows) and {r["Included in prices"] for r in rows} == {"No"}
    _, items = sheet(wb, "Line items")
    assert {(i["Description"], i["Currency"]) for i in items} == {("Desk", "GBP"), ("A4 Copier Paper", "INR")}


def test_included_tax_is_marked(user):
    gross = {**AT, "number": "BRUTTO", "tax_lines": [tax("VAT", 19, 8.68, "enthaltene MwSt. 19 %", included=True)]}
    stored(user, gross, "DE", "de", "brutto.pdf")
    _, rows = sheet(load_workbook(io.BytesIO(export.build_xlsx(export.documents_for_export(user)))), "Documents")
    assert rows[0]["Tax included in prices"] == "Yes" and rows[0]["VAT"] == 8.68


def test_csv_tax_lines_and_file_name(api, user):  # noqa: F811
    all_docs(user)
    resp = api.get("/api/v1/documents/export/?file=csv&table=taxes")
    assert resp.status_code == 200 and 'filename="mail2ledger-tax-lines-' in resp["Content-Disposition"]
    rows = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))
    assert len(rows) == 2 + 2 + 1 + 2
    qst = next(r for r in rows if r["Tax type"] == "QST")
    assert (qst["Rate %"], qst["Tax amount"], qst["Currency"]) == ("9.975", "19.95", "CAD")
    docs = list(csv.DictReader(io.StringIO(api.get("/api/v1/documents/export/?file=csv").content.decode("utf-8-sig"))))
    assert next(r for r in docs if r["Number"] == "UK-5")["VAT"] == "86.00"
    assert api.get("/api/v1/documents/export/?file=csv&table=nope").status_code == 400


def test_tax_lines_never_become_formulas(user):
    bad = {**AT, "tax_lines": [tax("VAT", 20, 46.32, '=HYPERLINK("http://evil.example","x")')]}
    stored(user, bad, "AT", "de", "bad.pdf")
    docs = export.documents_for_export(user)
    ws = load_workbook(io.BytesIO(export.build_xlsx(docs)))["Tax lines"]
    cell = next(c for r in ws.iter_rows(min_row=2) for c in r if isinstance(c.value, str) and "HYPERLINK" in c.value)
    assert cell.data_type == "s"
    assert "'=HYPERLINK" in export.build_csv(docs, "taxes").decode("utf-8-sig").replace('""', '"')


def test_real_german_invoice_and_its_duplicate(user, api):  # noqa: F811
    first = read(user, DE_INVOICE, "rechnung.pdf")
    read(user, [*DE_INVOICE, (50, 700, "Kopie")], "rechnung-kopie.pdf")
    _, rows = sheet(load_workbook(io.BytesIO(export.build_xlsx(export.documents_for_export(user)))), "Documents")
    assert [r["Country"] for r in rows] == ["DE", "DE"] and [r["VAT"] for r in rows] == [19, 19]
    assert rows[0]["Possible duplicate"] is None
    assert rows[1]["Possible duplicate"] == "Possible duplicate of rechnung.pdf"
    assert first.extraction.data["currency"] == "EUR" and rows[1]["Currency"] == "EUR"


def test_export_has_other_users_nothing(user, other_user):
    all_docs(user)
    assert export.documents_for_export(other_user) == []
