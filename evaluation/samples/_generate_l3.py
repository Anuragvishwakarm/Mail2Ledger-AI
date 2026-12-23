"""
L3 held-out samples (made up, marked SAMPLE). Written BEFORE their results were seen, and the
rules were NOT changed for them afterwards. They test what L3 adds:

    at/at-rechnung-3            German invoice from AUSTRIA (ATU number): German language must not mean Germany
    ca/ca-ab-invoice-3          Canada (Alberta), "$", and a date 05/12/2026 that can be read two ways (marked yellow)
    de/de-english-invoice-4     ENGLISH invoice from a GERMAN company: English language must not mean UK / India

Uses the drawing helpers of _generate.py (the existing samples are not made again).
Run: python evaluation/samples/_generate_l3.py   (needs requirements-tools.txt)
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
_src = (HERE / "_generate.py").read_text(encoding="utf-8")
_helpers: dict = {"__file__": str(HERE / "_generate.py")}
exec(_src[: _src.index("KEY: dict[str, dict] = {}")], _helpers)  # noqa: S102  helpers only, no samples made
r2, num_de, num_en = _helpers["r2"], _helpers["num_de"], _helpers["num_en"]
ca_bn, de_vat = _helpers["ca_bn"], _helpers["de_vat"]
build, items_answer = _helpers["build"], _helpers["items_answer"]

from stdnum.at import uid

NEW: dict[str, dict] = {}

# ===== Austria (German language) ===================================================================
# Note (L4): stdnum expects "U1234567" here, so this check digit is wrong. Kept: the app must warn.
ATU = "ATU" + "1234567" + str(uid.calc_check_digit("1234567"))
items = [
    {"desc": "Wartung Kaffeemaschine", "qty": 1, "price": 180.00, "rate": 20},
    {"desc": "Entkalkungstabletten (Packung)", "qty": 4, "price": 12.90, "rate": 20},
]
net = r2(sum(it["qty"] * it["price"] for it in items))
vat = r2(net * 0.20)
gross = r2(net + vat)
spec = {
    "title": "Sample AT Rechnung 3",
    "heading": "RECHNUNG",
    "seller_lines": [
        "Alpenblick Gastrotechnik GmbH (SAMPLE)",
        "Mariahilfer Straße 12, 1060 Wien, Österreich",
        f"UID-Nr.: {ATU}",
    ],
    "meta": [
        ("Rechnungsnummer:", "AT-2026-0931"),
        ("Rechnungsdatum:", "03.12.2026"),
        ("Fällig bis:", "17.12.2026"),
    ],
    "party_label": "Rechnungsempfänger:",
    "buyer_lines": ["Café Sonnenschein KG (SAMPLE)", "Getreidegasse 5, 5020 Salzburg"],
    "table_head": ["Pos.", "Bezeichnung", "Menge", "Einzelpreis", "USt.", "Betrag"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            num_de(it["price"]),
            f"{it['rate']} %",
            num_de(it["qty"] * it["price"]),
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [
        ("Zwischensumme", num_de(net) + " €", False),
        ("zzgl. 20 % USt.", num_de(vat) + " €", False),
        ("Gesamtbetrag", num_de(gross) + " €", True),
    ],
    "notes": ["Zahlbar ohne Abzug. Vielen Dank für Ihren Auftrag!"],
    "footer": "MUSTERDOKUMENT NUR FÜR SOFTWARETESTS (SAMPLE). Firmen, Nummern und Beträge sind erfunden.",
    "watermark": "MUSTER",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "heldout": True,
    "heldout_set": "L3",
    "language": "de",
    "country": "AT",
    "currency": "EUR",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "AT-2026-0931",
            "printed": "AT-2026-0931",
            "original_label": "Rechnungsnummer",
        },
        "date": {
            "value": "2026-12-03",
            "printed": "03.12.2026",
            "original_label": "Rechnungsdatum",
        },
        "due_date": {
            "value": "2026-12-17",
            "printed": "17.12.2026",
            "original_label": "Fällig bis",
        },
        "seller_name": {"value": "Alpenblick Gastrotechnik GmbH (SAMPLE)"},
        "buyer_name": {
            "value": "Café Sonnenschein KG (SAMPLE)",
            "original_label": "Rechnungsempfänger",
        },
        # added in L4, when the Austrian UID check was built
        "seller_tax_id": {
            "value": ATU,
            "type": "AT_VAT",
            "original_label": "UID-Nr.",
            "checksum_expected": False,
        },
        "subtotal": {
            "value": net,
            "printed": num_de(net) + " €",
            "original_label": "Zwischensumme",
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
            "name": "USt.",
            "rate": 20,
            "base": net,
            "amount": vat,
            "original_label": "zzgl. 20 % USt.",
        }
    ],
    "line_items": items_answer(items),
    "must_read": [
        "AT-2026-0931",
        "03.12.2026",
        num_de(gross),
        "Österreich",
        "Straße",
        "Fällig",
        "Café",
    ],
    "note": "Austrian UID is made up. Its check digit is WRONG (the L3 generator passed the digits without the 'U' to python-stdnum), so the app is right to warn about it. Kept on purpose as a test of the warning.",
}
NEW |= build("at", "at-rechnung-3", spec, answer, photo=False, seed=31)

# ===== Canada, Alberta: GST only, date that can be read two ways ==================================
BN_AB = ca_bn("82736451")
items = [
    {"desc": "Snow removal, parking lot (visit)", "qty": 3, "price": 145.00, "rate": 5},
    {"desc": "Ice melt, 20 kg bag", "qty": 8, "price": 18.75, "rate": 5},
]
net = r2(sum(it["qty"] * it["price"] for it in items))
gst = r2(net * 0.05)
gross = r2(net + gst)
spec = {
    "title": "Sample AB invoice 3",
    "heading": "INVOICE",
    "seller_lines": [
        "Prairie Peak Property Services Ltd. (SAMPLE)",
        "88 Example Street SW, Calgary, AB T2P 1J9",
        f"GST Registration: {BN_AB}",
    ],
    "meta": [
        ("Invoice No.:", "PPS-2291"),
        ("Invoice Date:", "05/12/2026"),
        ("Terms:", "Net 15"),
    ],
    "party_label": "Customer:",
    "buyer_lines": [
        "Bow River Dental Clinic (SAMPLE)",
        "301 Sample Ave NE, Calgary, AB T2E 3K4",
    ],
    "table_head": ["#", "Description", "Qty", "Rate", "Tax", "Amount"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            "$" + num_en(it["price"]),
            "GST",
            "$" + num_en(it["qty"] * it["price"]),
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [
        ("Subtotal", "$" + num_en(net), False),
        ("GST (5%)", "$" + num_en(gst), False),
        ("Balance Due", "$" + num_en(gross), True),
    ],
    "notes": ["Please make cheques payable to Prairie Peak Property Services Ltd."],
    "footer": "SAMPLE DOCUMENT FOR SOFTWARE TESTING ONLY. Companies, business numbers and amounts are made up.",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "heldout": True,
    "heldout_set": "L3",
    "language": "en",
    "country": "CA",
    "region": "AB",
    "currency": "CAD",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "PPS-2291",
            "printed": "PPS-2291",
            "original_label": "Invoice No.",
        },
        "date": {
            "value": "2026-12-05",
            "printed": "05/12/2026",
            "original_label": "Invoice Date",
            "note": "Can be read as 5 December or May 12: the app must mark it yellow.",
        },
        "seller_name": {"value": "Prairie Peak Property Services Ltd. (SAMPLE)"},
        "seller_tax_id": {
            "value": BN_AB,
            "type": "CA_BN",
            "original_label": "GST Registration",
        },
        "buyer_name": {
            "value": "Bow River Dental Clinic (SAMPLE)",
            "original_label": "Customer",
        },
        "subtotal": {
            "value": net,
            "printed": "$" + num_en(net),
            "original_label": "Subtotal",
        },
        "total": {
            "value": gross,
            "printed": "$" + num_en(gross),
            "original_label": "Balance Due",
        },
    },
    "expect_yellow": ["date"],
    "tax_lines": [
        {
            "type": "GST",
            "name": "GST",
            "rate": 5,
            "base": net,
            "amount": gst,
            "original_label": "GST (5%)",
        }
    ],
    "line_items": items_answer(items),
    "must_read": ["PPS-2291", "05/12/2026", BN_AB[:9], num_en(gross)],
}
NEW |= build("ca", "ca-ab-invoice-3", spec, answer, photo=False, seed=32)

# ===== Germany, invoice written in English =========================================================
DE4 = de_vat("27364519")
items = [
    {"desc": "Industrial sensor module TX-40", "qty": 10, "price": 86.50, "rate": 19},
    {"desc": "Calibration service (per unit)", "qty": 10, "price": 24.00, "rate": 19},
]
net = r2(sum(it["qty"] * it["price"] for it in items))
vat = r2(net * 0.19)
gross = r2(net + vat)
spec = {
    "title": "Sample DE English invoice 4",
    "heading": "INVOICE",
    "seller_lines": [
        "Rheintal Sensorik GmbH (SAMPLE)",
        "Am Hafen 7, 68159 Mannheim, Germany",
        f"VAT ID: {DE4}",
    ],
    "meta": [
        ("Invoice no.:", "RS-26-1184"),
        ("Date:", "9 December 2026"),
        ("Due date:", "8 January 2027"),
    ],
    "party_label": "Bill to:",
    "buyer_lines": [
        "Northgate Automation B.V. (SAMPLE)",
        "Example Street 10, Rotterdam",
    ],
    "table_head": ["Pos", "Description", "Qty", "Unit price", "VAT", "Amount"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            "EUR " + num_en(it["price"]),
            f"{it['rate']}%",
            "EUR " + num_en(it["qty"] * it["price"]),
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [
        ("Net amount", "EUR " + num_en(net), False),
        ("VAT 19%", "EUR " + num_en(vat), False),
        ("Total amount", "EUR " + num_en(gross), True),
    ],
    "notes": ["Payment by bank transfer within 30 days."],
    "footer": "SAMPLE DOCUMENT FOR SOFTWARE TESTING ONLY. Companies, VAT numbers and amounts are made up.",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "heldout": True,
    "heldout_set": "L3",
    "language": "en",
    "country": "DE",
    "currency": "EUR",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "RS-26-1184",
            "printed": "RS-26-1184",
            "original_label": "Invoice no.",
        },
        "date": {
            "value": "2026-12-09",
            "printed": "9 December 2026",
            "original_label": "Date",
        },
        "due_date": {
            "value": "2027-01-08",
            "printed": "8 January 2027",
            "original_label": "Due date",
        },
        "seller_name": {"value": "Rheintal Sensorik GmbH (SAMPLE)"},
        "seller_tax_id": {"value": DE4, "type": "DE_VAT", "original_label": "VAT ID"},
        "buyer_name": {
            "value": "Northgate Automation B.V. (SAMPLE)",
            "original_label": "Bill to",
        },
        "subtotal": {
            "value": net,
            "printed": "EUR " + num_en(net),
            "original_label": "Net amount",
        },
        "total": {
            "value": gross,
            "printed": "EUR " + num_en(gross),
            "original_label": "Total amount",
        },
    },
    "tax_lines": [
        {
            "type": "VAT",
            "name": "VAT",
            "rate": 19,
            "base": net,
            "amount": vat,
            "original_label": "VAT 19%",
        }
    ],
    "line_items": items_answer(items),
    "must_read": ["RS-26-1184", DE4, num_en(gross), "Mannheim"],
}
NEW |= build("de", "de-english-invoice-4", spec, answer, photo=False, seed=33)

key_file = HERE / "answer_key.json"
key = json.loads(key_file.read_text(encoding="utf-8"))
key |= NEW
key_file.write_text(
    json.dumps(dict(sorted(key.items())), indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8",
)
print(f"Made {len(NEW)} L3 held-out files; answer key now has {len(key)} files")
