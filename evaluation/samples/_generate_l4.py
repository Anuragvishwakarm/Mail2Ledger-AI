"""
L4 held-out samples (made up, marked SAMPLE). Written BEFORE their results were seen, and the
tax rules were NOT changed for them afterwards. They test what L4 adds:

    uk/uk-invoice-5        two VAT rates (20 % and 5 %) printed as "VAT @ 20% on £..." + GB VAT numbers with spaces
    ca/ca-qc-invoice-5     Quebec: GST 5 % + QST 9.975 % (three decimals), BN with spaces
    de/de-brutto-5         German receipt-style invoice with GROSS prices: "enthaltene MwSt." is already
                           inside the total, so it must not be added again (no false sum warning)

Uses the drawing helpers of _generate.py (the existing samples are not made again).
Run: python evaluation/samples/_generate_l4.py   (needs requirements-tools.txt)
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
_src = (HERE / "_generate.py").read_text(encoding="utf-8")
_helpers: dict = {"__file__": str(HERE / "_generate.py")}
exec(_src[: _src.index("KEY: dict[str, dict] = {}")], _helpers)  # noqa: S102  helpers only, no samples made
r2, num_de, num_en = _helpers["r2"], _helpers["num_de"], _helpers["num_en"]
ca_bn, de_vat, gb_vat = _helpers["ca_bn"], _helpers["de_vat"], _helpers["gb_vat"]
build, items_answer = _helpers["build"], _helpers["items_answer"]

NEW: dict[str, dict] = {}


def spaced_gb(v: str) -> str:  # GB123456789 -> GB 123 4567 89
    return f"{v[:2]} {v[2:5]} {v[5:9]} {v[9:]}"


# ===== UK: two VAT rates ===========================================================================
SELLER_GB = gb_vat("4417293")
BUYER_GB = gb_vat("6620158")
items = [
    {"desc": "Website maintenance (December)", "qty": 1, "price": 400.00, "rate": 20},
    {"desc": "Children's safety signs (pack)", "qty": 4, "price": 30.00, "rate": 5},
]
std = r2(400.00)
red = r2(4 * 30.00)
vat20, vat5 = r2(std * 0.20), r2(red * 0.05)
net = r2(std + red)
gross = r2(net + vat20 + vat5)
spec = {
    "title": "Sample UK Invoice 5",
    "heading": "INVOICE",
    "seller_lines": [
        "Harbourside Digital Ltd (SAMPLE)",
        "4 Quay Street, Bristol BS1 4DB, United Kingdom",
        f"VAT Reg. No.: {spaced_gb(SELLER_GB)}",
    ],
    "meta": [
        ("Invoice No:", "HD-5521"),
        ("Invoice Date:", "02/12/2026"),
        ("Payment Due:", "01/01/2027"),
    ],
    "party_label": "Invoice To:",
    "buyer_lines": [
        "Meadow Lane Nursery Ltd (SAMPLE)",
        "18 Meadow Lane, Bath BA1 2QT",
        f"Customer VAT No: {spaced_gb(BUYER_GB)}",
    ],
    "table_head": ["#", "Description", "Qty", "Unit Price", "VAT", "Net"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            "£" + num_en(it["price"]),
            f"{it['rate']}%",
            "£" + num_en(it["qty"] * it["price"]),
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [
        ("Net Total", "£" + num_en(net), False),
        (f"VAT @ 20% on £{num_en(std)}", "£" + num_en(vat20), False),
        (f"VAT @ 5% on £{num_en(red)}", "£" + num_en(vat5), False),
        ("Total Due (GBP)", "£" + num_en(gross), True),
    ],
    "notes": ["Please pay by bank transfer within 30 days."],
    "footer": "SAMPLE DOCUMENT FOR SOFTWARE TESTING ONLY. Companies, numbers and amounts are made up.",
    "watermark": "SAMPLE",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "heldout": True,
    "heldout_set": "L4",
    "language": "en",
    "country": "GB",
    "currency": "GBP",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "HD-5521",
            "printed": "HD-5521",
            "original_label": "Invoice No",
        },
        "date": {
            "value": "2026-12-02",
            "printed": "02/12/2026",
            "original_label": "Invoice Date",
        },
        "due_date": {
            "value": "2027-01-01",
            "printed": "01/01/2027",
            "original_label": "Payment Due",
        },
        "seller_name": {"value": "Harbourside Digital Ltd (SAMPLE)"},
        "buyer_name": {
            "value": "Meadow Lane Nursery Ltd (SAMPLE)",
            "original_label": "Invoice To",
        },
        "seller_tax_id": {
            "value": SELLER_GB,
            "type": "GB_VAT",
            "original_label": "VAT Reg. No.",
        },
        "buyer_tax_id": {
            "value": BUYER_GB,
            "type": "GB_VAT",
            "original_label": "Customer VAT No",
        },
        "subtotal": {
            "value": net,
            "printed": "£" + num_en(net),
            "original_label": "Net Total",
        },
        "total": {
            "value": gross,
            "printed": "£" + num_en(gross),
            "original_label": "Total Due (GBP)",
        },
    },
    "tax_lines": [
        {
            "type": "VAT",
            "name": "VAT",
            "rate": 20,
            "base": std,
            "amount": vat20,
            "original_label": f"VAT @ 20% on £{num_en(std)}",
        },
        {
            "type": "VAT",
            "name": "VAT",
            "rate": 5,
            "base": red,
            "amount": vat5,
            "original_label": f"VAT @ 5% on £{num_en(red)}",
        },
    ],
    "line_items": items_answer(items),
    "must_read": [
        "HD-5521",
        "02/12/2026",
        num_en(gross),
        num_en(vat20),
        num_en(vat5),
        "Harbourside",
    ],
}
NEW |= build("uk", "uk-invoice-5", spec, answer, photo=False, seed=41)

# ===== Canada, Quebec: GST + QST ===================================================================
BN_QC = ca_bn("71920384")
items = [
    {"desc": "Office chair repair (labour)", "qty": 2, "price": 85.00, "rate": 14.975},
    {"desc": "Replacement gas cylinder", "qty": 1, "price": 64.50, "rate": 14.975},
]
net = r2(sum(it["qty"] * it["price"] for it in items))
gst, qst = r2(net * 0.05), r2(net * 0.09975)
gross = r2(net + gst + qst)
spec = {
    "title": "Sample CA QC Invoice 5",
    "heading": "INVOICE",
    "seller_lines": [
        "Atelier Saint-Laurent Inc. (SAMPLE)",
        "1200 Rue Ontario Est, Montreal QC H2L 1R5, Canada",
        f"GST No.: {BN_QC[:9]} {BN_QC[9:]}",
    ],
    "meta": [
        ("Invoice #:", "ASL-2026-118"),
        ("Date:", "2026-12-04"),
        ("Terms:", "Net 15"),
    ],
    "party_label": "Bill To:",
    "buyer_lines": [
        "Plateau Coworking (SAMPLE)",
        "45 Avenue du Mont-Royal, Montreal QC H2T 1N9",
    ],
    "table_head": ["#", "Description", "Qty", "Rate", "Tax", "Amount"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            "$" + num_en(it["price"]),
            "GST/QST",
            "$" + num_en(it["qty"] * it["price"]),
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [
        ("Subtotal", "$" + num_en(net), False),
        ("GST (5%)", "$" + num_en(gst), False),
        ("QST (9.975%)", "$" + num_en(qst), False),
        ("Total CAD", "$" + num_en(gross), True),
    ],
    "notes": ["Thank you for your business."],
    "footer": "SAMPLE DOCUMENT FOR SOFTWARE TESTING ONLY. Companies, numbers and amounts are made up.",
    "watermark": "SAMPLE",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "heldout": True,
    "heldout_set": "L4",
    "language": "en",
    "country": "CA",
    "currency": "CAD",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "ASL-2026-118",
            "printed": "ASL-2026-118",
            "original_label": "Invoice #",
        },
        "date": {
            "value": "2026-12-04",
            "printed": "2026-12-04",
            "original_label": "Date",
        },
        "seller_name": {"value": "Atelier Saint-Laurent Inc. (SAMPLE)"},
        "buyer_name": {
            "value": "Plateau Coworking (SAMPLE)",
            "original_label": "Bill To",
        },
        "seller_tax_id": {"value": BN_QC, "type": "CA_BN", "original_label": "GST No."},
        "buyer_tax_id": {"value": None},
        "subtotal": {
            "value": net,
            "printed": "$" + num_en(net),
            "original_label": "Subtotal",
        },
        "total": {
            "value": gross,
            "printed": "$" + num_en(gross),
            "original_label": "Total CAD",
        },
    },
    "tax_lines": [
        {
            "type": "GST",
            "name": "GST",
            "rate": 5,
            "base": net,
            "amount": gst,
            "original_label": "GST (5%)",
        },
        {
            "type": "QST",
            "name": "QST",
            "rate": 9.975,
            "base": net,
            "amount": qst,
            "original_label": "QST (9.975%)",
        },
    ],
    "line_items": items_answer(items),
    "must_read": ["ASL-2026-118", "2026-12-04", num_en(gross), num_en(qst), "Montreal"],
}
NEW |= build("ca", "ca-qc-invoice-5", spec, answer, photo=False, seed=42)

# ===== Germany: gross prices, VAT already included ============================================
SELLER_DE = de_vat("30918275")
items = [
    {"desc": "Fahrradschlauch 28 Zoll", "qty": 2, "price": 8.90, "rate": 19},
    {"desc": "Bremsbeläge (Satz)", "qty": 1, "price": 21.90, "rate": 19},
    {"desc": "Montage", "qty": 1, "price": 25.00, "rate": 19},
]
gross = r2(sum(it["qty"] * it["price"] for it in items))
vat = r2(gross - gross / 1.19)
net = r2(gross - vat)
spec = {
    "title": "Sample DE Rechnung 5 brutto",
    "heading": "RECHNUNG",
    "seller_lines": [
        "Radwerk Lindenau (SAMPLE)",
        "Merseburger Straße 88, 04177 Leipzig, Deutschland",
        f"USt-IdNr.: {SELLER_DE}",
    ],
    "meta": [
        ("Rechnungs-Nr.:", "RW-26-0457"),
        ("Datum:", "07.12.2026"),
    ],
    "party_label": "Kunde:",
    "buyer_lines": ["Jonas Bäcker (SAMPLE)", "Lützner Straße 3, 04177 Leipzig"],
    "table_head": ["Pos.", "Artikel", "Menge", "Preis", "MwSt.", "Gesamt"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            num_de(it["price"]) + " €",
            "19 %",
            num_de(it["qty"] * it["price"]) + " €",
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [
        ("Gesamtbetrag", num_de(gross) + " €", True),
        ("Nettobetrag", num_de(net) + " €", False),
        ("enthaltene MwSt. 19 %", num_de(vat) + " €", False),
    ],
    "notes": ["Alle Preise inkl. MwSt. Bezahlt in bar."],
    "footer": "MUSTERDOKUMENT NUR FÜR SOFTWARETESTS (SAMPLE). Firmen, Nummern und Beträge sind erfunden.",
    "watermark": "MUSTER",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "heldout": True,
    "heldout_set": "L4",
    "language": "de",
    "country": "DE",
    "currency": "EUR",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "RW-26-0457",
            "printed": "RW-26-0457",
            "original_label": "Rechnungs-Nr.",
        },
        "date": {
            "value": "2026-12-07",
            "printed": "07.12.2026",
            "original_label": "Datum",
        },
        "seller_name": {"value": "Radwerk Lindenau (SAMPLE)"},
        "buyer_name": {"value": "Jonas Bäcker (SAMPLE)", "original_label": "Kunde"},
        "seller_tax_id": {
            "value": SELLER_DE,
            "type": "DE_VAT",
            "original_label": "USt-IdNr.",
        },
        "buyer_tax_id": {"value": None},
        "subtotal": {
            "value": net,
            "printed": num_de(net) + " €",
            "original_label": "Nettobetrag",
        },
        "total": {
            "value": gross,
            "printed": num_de(gross) + " €",
            "original_label": "Gesamtbetrag",
        },
    },
    "tax_lines": [
        {
            "type": "VAT",
            "name": "MwSt.",
            "rate": 19,
            "base": None,
            "amount": vat,
            "included": True,
            "original_label": "enthaltene MwSt. 19 %",
        },
    ],
    "line_items": items_answer(items),
    "must_read": [
        "RW-26-0457",
        "07.12.2026",
        num_de(gross),
        "Bremsbeläge",
        "Straße",
        "Bäcker",
    ],
}
NEW |= build("de", "de-brutto-5", spec, answer, photo=False, seed=43)

key_file = HERE / "answer_key.json"
key = json.loads(key_file.read_text(encoding="utf-8"))
key |= NEW
key_file.write_text(
    json.dumps(dict(sorted(key.items())), indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8",
)
print(f"{len(NEW)} files written; answer key now has {len(key)} files")
