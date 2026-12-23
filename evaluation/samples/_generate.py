"""
L1: make synthetic multilingual SAMPLE invoices and their answer key.

    python evaluation/samples/_generate.py

Every company, address, tax ID, bank detail and amount is made up and every page says
SAMPLE. Tax IDs are built so their format and check digit are valid; they were never
looked up and may by chance match a real registration, so never use them for anything
except testing. Needs reportlab (dev tool only, not an app dependency), pypdfium2, Pillow.

Output (next to this file):
    de/ uk/ ca/ fr/          digital PDF, scan JPG, image-only scan PDF (+ a photo JPG for DE and UK)
    india/                   copies of the existing Indian samples
    answer_key.json          expected values for every file
"""

import json
import random
import subprocess
import sys
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from stdnum import luhn
from stdnum.iso7064 import mod_11_10

HERE = Path(__file__).parent
W, H = A4

# --- Number formats per country (printed form) ------------------------------------------


def num_en(v: float) -> str:
    return f"{v:,.2f}"


def num_de(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def num_fr(v: float) -> str:
    return f"{v:,.2f}".replace(",", " ").replace(".", ",")


def r2(v: float) -> float:
    return round(v + 1e-9, 2)


# --- Made-up but check-digit-valid tax IDs ---------------------------------------------------


def de_vat(body8: str) -> str:
    return "DE" + body8 + mod_11_10.calc_check_digit(body8)


def gb_vat(body7: str) -> str:
    weights = (8, 7, 6, 5, 4, 3, 2)
    s = sum(w * int(d) for w, d in zip(weights, body7, strict=True))
    check = (-s) % 97
    return f"GB{body7}{check:02d}"


def ca_bn(body8: str, program: str = "RT0001") -> str:
    return body8 + luhn.calc_check_digit(body8) + program


def fr_vat(siren8: str) -> str:
    siren = siren8 + luhn.calc_check_digit(siren8)
    key = (12 + 3 * (int(siren) % 97)) % 97
    return f"FR{key:02d}{siren}"


# --- Drawing ---------------------------------------------------------------------------------


def draw_invoice(path: Path, d: dict) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(d["title"])
    c.saveState()
    c.setFillColor(colors.Color(0.86, 0.86, 0.86))
    c.setFont("Helvetica-Bold", 60)
    c.translate(W / 2, H / 2)
    c.rotate(35)
    c.drawCentredString(0, 0, d.get("watermark", "SAMPLE"))
    c.restoreState()

    y = H - 20 * mm
    c.setFont("Helvetica-Bold", 15)
    c.drawString(15 * mm, y, d["seller_lines"][0])
    c.setFont("Helvetica", 9)
    for line in d["seller_lines"][1:]:
        y -= 4.5 * mm
        c.drawString(15 * mm, y, line)

    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(W - 15 * mm, H - 20 * mm, d["heading"])
    c.setFont("Helvetica", 9)
    ry = H - 27 * mm
    for k, v in d["meta"]:
        c.drawRightString(W - 52 * mm, ry, k)
        c.drawRightString(W - 15 * mm, ry, v)
        ry -= 4.5 * mm

    y = min(y, ry) - 8 * mm
    c.line(15 * mm, y, W - 15 * mm, y)
    y -= 6 * mm
    c.setFont("Helvetica-Bold", 9)
    c.drawString(15 * mm, y, d["party_label"])
    c.setFont("Helvetica", 9)
    for line in d["buyer_lines"]:
        y -= 4.5 * mm
        c.drawString(15 * mm, y, line)

    y -= 10 * mm
    heads = d["table_head"]
    # x positions (mm): first column left, description left, the rest right-aligned
    xs = [15, 27, 120, 142, 160, W / mm - 17]
    c.setFillColor(colors.Color(0.92, 0.92, 0.95))
    c.rect(15 * mm, y - 2 * mm, W - 30 * mm, 7 * mm, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(xs[0] * mm, y, heads[0])
    c.drawString(xs[1] * mm, y, heads[1])
    for x, h in zip(xs[2:], heads[2:], strict=True):
        c.drawRightString(x * mm, y, h)
    c.setFont("Helvetica", 9)
    for row in d["rows"]:
        y -= 7 * mm
        c.drawString(xs[0] * mm, y, row[0])
        c.drawString(xs[1] * mm, y, row[1])
        for x, v in zip(xs[2:], row[2:], strict=True):
            c.drawRightString(x * mm, y, v)
    y -= 4 * mm
    c.line(15 * mm, y, W - 15 * mm, y)

    y -= 8 * mm
    for k, v, bold in d["totals"]:
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 10 if bold else 9)
        c.drawRightString(W - 55 * mm, y, k)
        c.drawRightString(W - 17 * mm, y, v)
        y -= 5.5 * mm

    y -= 5 * mm
    c.setFont("Helvetica", 9)
    for line in d.get("notes", []):
        c.drawString(15 * mm, y, line)
        y -= 4.5 * mm

    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(colors.red)
    c.drawCentredString(W / 2, 12 * mm, d["footer"])
    c.showPage()
    c.save()


def scan_versions(pdf_path: Path, seed: int, photo: bool) -> list[str]:
    """Scanned JPG + image-only PDF (and a phone-photo JPG). Returns the file names made."""
    doc = pdfium.PdfDocument(str(pdf_path))
    page = doc[0].render(scale=200 / 72).to_pil().convert("L")
    doc.close()
    rnd = random.Random(seed)
    stem = pdf_path.stem
    made = []

    img = page.rotate(
        rnd.uniform(1.0, 1.8), resample=Image.BICUBIC, expand=True, fillcolor=245
    )
    px = img.load()
    w, h = img.size
    for _ in range(w * h // 70):  # photocopy speckles
        px[rnd.randrange(w), rnd.randrange(h)] = rnd.choice((90, 140, 200))
    img = img.filter(ImageFilter.GaussianBlur(0.7)).point(
        lambda v: min(255, int(v * 0.93 + 12))
    )
    img.save(pdf_path.with_name(f"{stem}-scan.jpg"), quality=62)
    img.convert("RGB").save(pdf_path.with_name(f"{stem}-scan.pdf"), resolution=200)
    made += [f"{stem}-scan.jpg", f"{stem}-scan.pdf"]

    if photo:  # phone photo: more tilt, uneven light, warm paper, lower JPEG quality
        p = page.convert("RGB").rotate(
            -rnd.uniform(2.5, 3.5),
            resample=Image.BICUBIC,
            expand=True,
            fillcolor=(205, 200, 190),
        )
        shade = Image.new("L", p.size, 0)
        draw = ImageDraw.Draw(shade)
        for i in range(p.size[0]):
            draw.line([(i, 0), (i, p.size[1])], fill=int(45 * i / p.size[0]))
        dark = Image.new("RGB", p.size, (0, 0, 0))
        p = Image.composite(dark, p, shade)
        p = Image.blend(p, Image.new("RGB", p.size, (250, 240, 220)), 0.08)
        p = p.filter(ImageFilter.GaussianBlur(0.9)).resize(
            (int(p.size[0] * 0.8), int(p.size[1] * 0.8))
        )
        p.save(pdf_path.with_name(f"{stem}-photo.jpg"), quality=55)
        made.append(f"{stem}-photo.jpg")
    return made


# --- Building one invoice + its answer --------------------------------------------------


def build(folder, name, spec, answer, photo=False, seed=1):
    out = HERE / folder
    out.mkdir(parents=True, exist_ok=True)
    pdf = out / f"{name}.pdf"
    draw_invoice(pdf, spec)
    files = {f"{folder}/{name}.pdf": "digital_pdf"}
    for f in scan_versions(pdf, seed, photo):
        files[f"{folder}/{f}"] = (
            "photo_jpg"
            if f.endswith("photo.jpg")
            else ("scan_jpg" if f.endswith(".jpg") else "scan_pdf")
        )
    entries = {}
    for f, kind in files.items():
        entry = {"kind": kind, "twin": f"{folder}/{name}.pdf"} | answer
        entries[f] = entry
    return entries


def items_answer(items):
    return [
        {
            "description": it["desc"],
            "qty": it["qty"],
            "unit_price": it["price"],
            "tax_rate": it["rate"],
            "amount": r2(it["qty"] * it["price"]),
        }
        for it in items
    ]


def tax_split(items):
    by_rate: dict[float, float] = {}
    for it in items:
        by_rate[it["rate"]] = by_rate.get(it["rate"], 0) + it["qty"] * it["price"]
    return {rate: r2(base) for rate, base in sorted(by_rate.items(), reverse=True)}


KEY: dict[str, dict] = {}

# ===== Germany (German) ======================================================================
SELLER_DE = de_vat("81547293")
BUYER_DE = de_vat("27360418")
items = [
    {
        "desc": "Druckerpapier A4, 80 g/m² (Karton, 5 x 500 Blatt)",
        "qty": 5,
        "price": 24.90,
        "rate": 19,
    },
    {"desc": "Kugelschreiber blau (50 Stück)", "qty": 2, "price": 18.50, "rate": 19},
    {
        "desc": "Fachbuch: Buchführung für Einsteiger",
        "qty": 1,
        "price": 39.90,
        "rate": 7,
    },
]
bases = tax_split(items)
taxes = {rate: r2(base * rate / 100) for rate, base in bases.items()}
net = r2(sum(bases.values()))
gross = r2(net + sum(taxes.values()))
spec = {
    "title": "Musterrechnung",
    "heading": "RECHNUNG",
    "seller_lines": [
        "Bergmann Bürobedarf GmbH (SAMPLE)",
        "Musterstraße 12, 10115 Berlin, Deutschland",
        f"USt-IdNr.: {SELLER_DE}    Steuernummer: 37/000/00001",
    ],
    "meta": [
        ("Rechnungsnummer:", "RE-2026-1042"),
        ("Rechnungsdatum:", "05.12.2026"),
        ("Leistungsdatum:", "03.12.2026"),
        ("Fälligkeitsdatum:", "19.12.2026"),
        ("Kundennummer:", "K-20931"),
    ],
    "party_label": "Rechnungsempfänger:",
    "buyer_lines": [
        "Schäfer & Söhne Handels KG (SAMPLE)",
        "Hauptstraße 5, 80331 München",
        f"USt-IdNr.: {BUYER_DE}",
    ],
    "table_head": ["Pos.", "Beschreibung", "Menge", "Einzelpreis", "MwSt.", "Betrag"],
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
    "totals": [("Nettobetrag", num_de(net) + " €", False)]
    + [
        (
            f"zzgl. MwSt. {rate} % auf {num_de(bases[rate])} €",
            num_de(taxes[rate]) + " €",
            False,
        )
        for rate in bases
    ]
    + [("Gesamtbetrag (EUR)", num_de(gross) + " €", True)],
    "notes": [
        "Zahlbar innerhalb von 14 Tagen ohne Abzug.",
        "Bankverbindung: Musterbank, IBAN DE00 0000 0000 0000 0000 00 (SAMPLE)",
    ],
    "footer": "MUSTERDOKUMENT NUR FÜR SOFTWARETESTS (SAMPLE). Firmen, Steuernummern und Beträge sind erfunden.",
    "watermark": "MUSTER",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "language": "de",
    "country": "DE",
    "currency": "EUR",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "RE-2026-1042",
            "printed": "RE-2026-1042",
            "original_label": "Rechnungsnummer",
        },
        "date": {
            "value": "2026-12-05",
            "printed": "05.12.2026",
            "original_label": "Rechnungsdatum",
        },
        "service_date": {
            "value": "2026-12-03",
            "printed": "03.12.2026",
            "original_label": "Leistungsdatum",
        },
        "due_date": {
            "value": "2026-12-19",
            "printed": "19.12.2026",
            "original_label": "Fälligkeitsdatum",
        },
        "seller_name": {"value": "Bergmann Bürobedarf GmbH (SAMPLE)"},
        "seller_tax_id": {
            "value": SELLER_DE,
            "type": "DE_VAT",
            "original_label": "USt-IdNr.",
        },
        "buyer_name": {
            "value": "Schäfer & Söhne Handels KG (SAMPLE)",
            "original_label": "Rechnungsempfänger",
        },
        "buyer_tax_id": {
            "value": BUYER_DE,
            "type": "DE_VAT",
            "original_label": "USt-IdNr.",
        },
        "subtotal": {
            "value": net,
            "printed": num_de(net) + " €",
            "original_label": "Nettobetrag",
        },
        "total": {
            "value": gross,
            "printed": num_de(gross) + " €",
            "original_label": "Gesamtbetrag (EUR)",
        },
    },
    "tax_lines": [
        {
            "type": "VAT",
            "name": "MwSt.",
            "rate": rate,
            "base": bases[rate],
            "amount": taxes[rate],
            "original_label": f"zzgl. MwSt. {rate} % auf {num_de(bases[rate])} €",
        }
        for rate in bases
    ],
    "line_items": items_answer(items),
    "must_read": [
        "RE-2026-1042",
        "05.12.2026",
        SELLER_DE,
        BUYER_DE,
        num_de(gross),
        num_de(net),
        "Rechnungsnummer",
        "Fälligkeitsdatum",
        "Bürobedarf",
        "Schäfer",
        "Söhne",
        "Straße" if False else "Hauptstraße",
        "München",
        "Buchführung",
        "Stück",
    ],
}
KEY |= build("de", "de-rechnung", spec, answer, photo=True, seed=11)

# ===== United Kingdom (English) ====================================================================
SELLER_GB = gb_vat("4829173")
items = [
    {"desc": "Office chairs, ergonomic, black", "qty": 2, "price": 149.00, "rate": 20},
    {"desc": "LED desk lamps", "qty": 4, "price": 22.50, "rate": 20},
    {"desc": "Children's car seat (reduced rate)", "qty": 1, "price": 85.00, "rate": 5},
]
bases = tax_split(items)
taxes = {rate: r2(base * rate / 100) for rate, base in bases.items()}
net = r2(sum(bases.values()))
gross = r2(net + sum(taxes.values()))
spec = {
    "title": "Sample UK VAT invoice",
    "heading": "VAT INVOICE",
    "seller_lines": [
        "Thistle & Oak Supplies Ltd (SAMPLE)",
        "21 Example Street, Manchester M1 2AB, United Kingdom",
        f"VAT Reg No: GB {SELLER_GB[2:5]} {SELLER_GB[5:9]} {SELLER_GB[9:]}    Company No: 00000000",
    ],
    "meta": [
        ("Invoice No:", "TOS-58213"),
        ("Invoice Date:", "05/12/2026"),
        ("Tax Point:", "05/12/2026"),
        ("Due Date:", "04/01/2027"),
    ],
    "party_label": "Bill To:",
    "buyer_lines": [
        "Harbourview Consulting Ltd (SAMPLE)",
        "3 Sample Lane, London EC1A 1BB",
    ],
    "table_head": ["#", "Description", "Qty", "Unit Price", "VAT %", "Net Amount"],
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
    "totals": [("Subtotal (net)", "£" + num_en(net), False)]
    + [(f"VAT @ {rate}%", "£" + num_en(taxes[rate]), False) for rate in bases]
    + [("Total (GBP)", "£" + num_en(gross), True)],
    "notes": [
        "Payment terms: 30 days",
        "Bank: Sample Bank plc, Sort code 00-00-00, Account 00000000 (SAMPLE)",
    ],
    "footer": "SAMPLE DOCUMENT FOR SOFTWARE TESTING ONLY. Companies, VAT numbers and amounts are made up.",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "language": "en",
    "country": "GB",
    "currency": "GBP",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "TOS-58213",
            "printed": "TOS-58213",
            "original_label": "Invoice No",
        },
        "date": {
            "value": "2026-12-05",
            "printed": "05/12/2026",
            "original_label": "Invoice Date",
        },
        "due_date": {
            "value": "2027-01-04",
            "printed": "04/01/2027",
            "original_label": "Due Date",
        },
        "seller_name": {"value": "Thistle & Oak Supplies Ltd (SAMPLE)"},
        "seller_tax_id": {
            "value": SELLER_GB,
            "type": "GB_VAT",
            "original_label": "VAT Reg No",
        },
        "buyer_name": {
            "value": "Harbourview Consulting Ltd (SAMPLE)",
            "original_label": "Bill To",
        },
        "buyer_tax_id": {"value": None},
        "subtotal": {
            "value": net,
            "printed": "£" + num_en(net),
            "original_label": "Subtotal (net)",
        },
        "total": {
            "value": gross,
            "printed": "£" + num_en(gross),
            "original_label": "Total (GBP)",
        },
    },
    "tax_lines": [
        {
            "type": "VAT",
            "name": "VAT",
            "rate": rate,
            "base": bases[rate],
            "amount": taxes[rate],
            "original_label": f"VAT @ {rate}%",
        }
        for rate in bases
    ],
    "line_items": items_answer(items),
    "must_read": [
        "TOS-58213",
        "05/12/2026",
        SELLER_GB[2:5],
        num_en(gross),
        num_en(net),
        "Children's",
        "£",
    ],
}
KEY |= build("uk", "uk-vat-invoice", spec, answer, photo=True, seed=12)

# ===== Canada, British Columbia (English): GST + PST =============================================
BN_BC = ca_bn("71845293")
items = [
    {"desc": "Laser printer toner cartridge", "qty": 2, "price": 89.99, "rate": 12},
    {"desc": "Copy paper, case of 10 reams", "qty": 3, "price": 54.50, "rate": 12},
]
net = r2(sum(it["qty"] * it["price"] for it in items))
gst = r2(net * 0.05)
pst = r2(net * 0.07)
gross = r2(net + gst + pst)
spec = {
    "title": "Sample BC invoice",
    "heading": "INVOICE",
    "seller_lines": [
        "Cedar Coast Office Supply Inc. (SAMPLE)",
        "450 Example Ave, Vancouver, BC V6B 1A1, Canada",
        f"GST/HST No: {BN_BC[:9]} {BN_BC[9:]}    PST No: PST-0000-0000",
    ],
    "meta": [
        ("Invoice #:", "CCO-10477"),
        ("Invoice Date:", "Dec 5, 2026"),
        ("Due Date:", "Jan 4, 2027"),
    ],
    "party_label": "Bill To:",
    "buyer_lines": [
        "Maple Ridge Accounting Ltd. (SAMPLE)",
        "1200 Sample Rd, Burnaby, BC V5H 2E2",
    ],
    "table_head": ["#", "Description", "Qty", "Unit Price", "Tax", "Amount"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            "$" + num_en(it["price"]),
            "GST+PST",
            "$" + num_en(it["qty"] * it["price"]),
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [
        ("Subtotal", "$" + num_en(net), False),
        ("GST 5%", "$" + num_en(gst), False),
        ("PST 7%", "$" + num_en(pst), False),
        ("Total (CAD)", "$" + num_en(gross), True),
    ],
    "notes": ["Terms: Net 30"],
    "footer": "SAMPLE DOCUMENT FOR SOFTWARE TESTING ONLY. Companies, business numbers and amounts are made up.",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "language": "en",
    "country": "CA",
    "region": "BC",
    "currency": "CAD",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "CCO-10477",
            "printed": "CCO-10477",
            "original_label": "Invoice #",
        },
        "date": {
            "value": "2026-12-05",
            "printed": "Dec 5, 2026",
            "original_label": "Invoice Date",
        },
        "due_date": {
            "value": "2027-01-04",
            "printed": "Jan 4, 2027",
            "original_label": "Due Date",
        },
        "seller_name": {"value": "Cedar Coast Office Supply Inc. (SAMPLE)"},
        "seller_tax_id": {
            "value": BN_BC,
            "type": "CA_BN",
            "original_label": "GST/HST No",
        },
        "buyer_name": {
            "value": "Maple Ridge Accounting Ltd. (SAMPLE)",
            "original_label": "Bill To",
        },
        "buyer_tax_id": {"value": None},
        "subtotal": {
            "value": net,
            "printed": "$" + num_en(net),
            "original_label": "Subtotal",
        },
        "total": {
            "value": gross,
            "printed": "$" + num_en(gross),
            "original_label": "Total (CAD)",
        },
    },
    "tax_lines": [
        {
            "type": "GST",
            "name": "GST",
            "rate": 5,
            "base": net,
            "amount": gst,
            "original_label": "GST 5%",
        },
        {
            "type": "PST",
            "name": "PST",
            "rate": 7,
            "base": net,
            "amount": pst,
            "original_label": "PST 7%",
        },
    ],
    "line_items": [dict(x, tax_rate=12) for x in items_answer(items)],
    "must_read": ["CCO-10477", "Dec 5, 2026", BN_BC[:9], num_en(gross), "GST", "PST"],
}
KEY |= build("ca", "ca-bc-invoice", spec, answer, seed=13)

# ===== Canada, Ontario (English): HST ==========================================================
BN_ON = ca_bn("80213374")
items = [
    {
        "desc": "Managed IT support - December 2026",
        "qty": 1,
        "price": 1200.00,
        "rate": 13,
    },
    {"desc": "Laptop setup and data migration", "qty": 3, "price": 150.00, "rate": 13},
]
net = r2(sum(it["qty"] * it["price"] for it in items))
hst = r2(net * 0.13)
gross = r2(net + hst)
spec = {
    "title": "Sample Ontario invoice",
    "heading": "INVOICE",
    "seller_lines": [
        "Great Lakes IT Services Inc. (SAMPLE)",
        "99 Sample St W, Toronto, ON M5V 2T6, Canada",
        f"HST Reg. No: {BN_ON[:9]} {BN_ON[9:]}",
    ],
    "meta": [
        ("Invoice Number:", "GL-2026-311"),
        ("Date:", "2026-12-05"),
        ("Due:", "2027-01-04"),
    ],
    "party_label": "Bill To:",
    "buyer_lines": [
        "Northern Pine Retail Corp. (SAMPLE)",
        "15 Example Blvd, Ottawa, ON K1P 1J1",
    ],
    "table_head": ["#", "Description", "Qty", "Rate", "HST", "Amount"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            num_en(it["price"]),
            "13%",
            num_en(it["qty"] * it["price"]),
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [
        ("Subtotal", num_en(net), False),
        ("HST 13% (ON)", num_en(hst), False),
        ("Total CAD", "$" + num_en(gross), True),
    ],
    "notes": ["Please pay within 30 days. Thank you for your business."],
    "footer": "SAMPLE DOCUMENT FOR SOFTWARE TESTING ONLY. Companies, business numbers and amounts are made up.",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "language": "en",
    "country": "CA",
    "region": "ON",
    "currency": "CAD",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "GL-2026-311",
            "printed": "GL-2026-311",
            "original_label": "Invoice Number",
        },
        "date": {
            "value": "2026-12-05",
            "printed": "2026-12-05",
            "original_label": "Date",
        },
        "due_date": {
            "value": "2027-01-04",
            "printed": "2027-01-04",
            "original_label": "Due",
        },
        "seller_name": {"value": "Great Lakes IT Services Inc. (SAMPLE)"},
        "seller_tax_id": {
            "value": BN_ON,
            "type": "CA_BN",
            "original_label": "HST Reg. No",
        },
        "buyer_name": {
            "value": "Northern Pine Retail Corp. (SAMPLE)",
            "original_label": "Bill To",
        },
        "buyer_tax_id": {"value": None},
        "subtotal": {
            "value": net,
            "printed": num_en(net),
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
            "type": "HST",
            "name": "HST",
            "rate": 13,
            "base": net,
            "amount": hst,
            "original_label": "HST 13% (ON)",
        }
    ],
    "line_items": items_answer(items),
    "must_read": ["GL-2026-311", "2026-12-05", BN_ON[:9], num_en(gross), "HST"],
}
KEY |= build("ca", "ca-on-invoice", spec, answer, seed=14)

# ===== France (French): only for the OCR comparison in L2 ===========================================
SELLER_FR = fr_vat("73282932")
items = [
    {"desc": "Éclairage LED pour vitrine", "qty": 2, "price": 189.00, "rate": 20},
    {
        "desc": "Installation électrique (main-d'œuvre)",
        "qty": 1,
        "price": 240.00,
        "rate": 20,
    },
]
net = r2(sum(it["qty"] * it["price"] for it in items))
tva = r2(net * 0.20)
gross = r2(net + tva)
spec = {
    "title": "Facture exemple",
    "heading": "FACTURE",
    "seller_lines": [
        "Atelier Lumière SARL (SAMPLE)",
        "8 rue de l'Exemple, 69002 Lyon, France",
        f"N° TVA intracommunautaire : {SELLER_FR}",
    ],
    "meta": [
        ("N° de facture :", "F-2026-0587"),
        ("Date de facture :", "05/12/2026"),
        ("Date d'échéance :", "04/01/2027"),
    ],
    "party_label": "Facturé à :",
    "buyer_lines": [
        "Boulangerie Dupré & Fils (SAMPLE)",
        "14 avenue Exemple, 13001 Marseille",
    ],
    "table_head": ["Réf.", "Désignation", "Qté", "Prix unit. HT", "TVA", "Montant HT"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            num_fr(it["price"]) + " €",
            "20 %",
            num_fr(it["qty"] * it["price"]) + " €",
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [
        ("Total HT", num_fr(net) + " €", False),
        ("TVA 20 %", num_fr(tva) + " €", False),
        ("Total TTC (EUR)", num_fr(gross) + " €", True),
    ],
    "notes": [
        "Conditions de paiement : 30 jours. Pas d'escompte pour paiement anticipé."
    ],
    "footer": "DOCUMENT D'EXEMPLE POUR TESTS LOGICIELS (SAMPLE). Sociétés, numéros et montants fictifs.",
    "watermark": "EXEMPLE",
}
answer = {
    "purpose": ["ocr"],  # French is only used to compare OCR engines in L2
    "language": "fr",
    "country": "FR",
    "currency": "EUR",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "F-2026-0587",
            "printed": "F-2026-0587",
            "original_label": "N° de facture",
        },
        "date": {
            "value": "2026-12-05",
            "printed": "05/12/2026",
            "original_label": "Date de facture",
        },
        "due_date": {
            "value": "2027-01-04",
            "printed": "04/01/2027",
            "original_label": "Date d'échéance",
        },
        "seller_name": {"value": "Atelier Lumière SARL (SAMPLE)"},
        "seller_tax_id": {
            "value": SELLER_FR,
            "type": "FR_VAT",
            "original_label": "N° TVA intracommunautaire",
        },
        "buyer_name": {
            "value": "Boulangerie Dupré & Fils (SAMPLE)",
            "original_label": "Facturé à",
        },
        "buyer_tax_id": {"value": None},
        "subtotal": {
            "value": net,
            "printed": num_fr(net) + " €",
            "original_label": "Total HT",
        },
        "total": {
            "value": gross,
            "printed": num_fr(gross) + " €",
            "original_label": "Total TTC (EUR)",
        },
    },
    "tax_lines": [
        {
            "type": "VAT",
            "name": "TVA",
            "rate": 20,
            "base": net,
            "amount": tva,
            "original_label": "TVA 20 %",
        }
    ],
    "line_items": items_answer(items),
    "must_read": [
        "F-2026-0587",
        "05/12/2026",
        SELLER_FR,
        num_fr(gross),
        "Lumière",
        "Éclairage",
        "électrique",
        "œuvre",
        "échéance",
        "Désignation",
        "Facturé",
    ],
}
KEY |= build("fr", "fr-facture", spec, answer, seed=15)

# ===== HELD-OUT samples (written AFTER the proposed rules, with other wording and layout) =====
# They check that the proposed rules were not just fitted to the samples above.
SELLER_DE2 = de_vat("14736925")
items = [
    {
        "desc": "LED-Panel 60 x 60 cm, neutralweiß",
        "qty": 4,
        "price": 312.25,
        "rate": 19,
    },
    {"desc": "Montage und Inbetriebnahme (Std.)", "qty": 6, "price": 68.00, "rate": 19},
]
bases = tax_split(items)
taxes = {rate: r2(base * rate / 100) for rate, base in bases.items()}
net = r2(sum(bases.values()))
gross = r2(net + sum(taxes.values()))
spec = {
    "title": "Musterrechnung 2",
    "heading": "Rechnung",
    "seller_lines": [
        "Hoffmann Elektrotechnik e.K. (SAMPLE)",
        "Lindenweg 8, 50667 Köln",
        f"USt-ID: {SELLER_DE2[:2]} {SELLER_DE2[2:5]} {SELLER_DE2[5:8]} {SELLER_DE2[8:]}",
    ],
    "meta": [
        ("Rechnungs-Nr.:", "2026/00517"),
        ("Datum:", "28.11.2026"),
        ("Kunden-Nr.:", "10044"),
        ("Zahlungsziel:", "12.12.2026"),
    ],
    "party_label": "Kunde:",
    "buyer_lines": [
        "Müller Gastronomie GmbH (SAMPLE)",
        "Königsallee 21, 40212 Düsseldorf",
    ],
    "table_head": ["Pos", "Bezeichnung", "Anzahl", "Preis", "USt.", "Gesamt"],
    "rows": [
        [
            str(i),
            it["desc"],
            str(it["qty"]),
            num_de(it["price"]),
            f"{it['rate']}%",
            num_de(it["qty"] * it["price"]),
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [("Summe netto", num_de(net) + " EUR", False)]
    + [(f"USt. {rate} %", num_de(taxes[rate]) + " EUR", False) for rate in bases]
    + [("Rechnungsbetrag", num_de(gross) + " EUR", True)],
    "notes": ["Bitte überweisen Sie den Betrag bis zum 12.12.2026."],
    "footer": "MUSTERDOKUMENT NUR FÜR SOFTWARETESTS (SAMPLE). Firmen, Steuernummern und Beträge sind erfunden.",
    "watermark": "MUSTER",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "heldout": True,
    "language": "de",
    "country": "DE",
    "currency": "EUR",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "2026/00517",
            "printed": "2026/00517",
            "original_label": "Rechnungs-Nr.",
        },
        "date": {
            "value": "2026-11-28",
            "printed": "28.11.2026",
            "original_label": "Datum",
        },
        "due_date": {
            "value": "2026-12-12",
            "printed": "12.12.2026",
            "original_label": "Zahlungsziel",
        },
        "seller_name": {"value": "Hoffmann Elektrotechnik e.K. (SAMPLE)"},
        "seller_tax_id": {
            "value": SELLER_DE2,
            "type": "DE_VAT",
            "original_label": "USt-ID",
        },
        "buyer_name": {
            "value": "Müller Gastronomie GmbH (SAMPLE)",
            "original_label": "Kunde",
        },
        "subtotal": {
            "value": net,
            "printed": num_de(net) + " EUR",
            "original_label": "Summe netto",
        },
        "total": {
            "value": gross,
            "printed": num_de(gross) + " EUR",
            "original_label": "Rechnungsbetrag",
        },
    },
    "tax_lines": [
        {
            "type": "VAT",
            "name": "USt.",
            "rate": rate,
            "base": bases[rate],
            "amount": taxes[rate],
            "original_label": f"USt. {rate} %",
        }
        for rate in bases
    ],
    "line_items": items_answer(items),
    "must_read": [
        "2026/00517",
        "28.11.2026",
        num_de(gross),
        num_de(net),
        "Köln",
        "Müller",
        "Königsallee",
        "Düsseldorf",
        "neutralweiß",
        "überweisen",
    ],
}
KEY |= build("de", "de-rechnung-2", spec, answer, photo=False, seed=21)

SELLER_GB2 = gb_vat("7316248")
items = [
    {
        "desc": "Business cards, 400gsm (box of 500)",
        "qty": 6,
        "price": 38.40,
        "rate": 20,
    },
    {"desc": "Roll-up banner 850 x 2000 mm", "qty": 2, "price": 119.95, "rate": 20},
]
bases = tax_split(items)
taxes = {rate: r2(base * rate / 100) for rate, base in bases.items()}
net = r2(sum(bases.values()))
gross = r2(net + sum(taxes.values()))
spec = {
    "title": "Sample UK invoice 2",
    "heading": "INVOICE",
    "seller_lines": [
        "Pennine Print Works Ltd (SAMPLE)",
        "4 Mill Road, Leeds LS1 4AB, UK",
        f"VAT No. {SELLER_GB2}",
    ],
    "meta": [
        ("Invoice Number:", "PPW/2026/118"),
        ("Date of issue:", "28 November 2026"),
        ("Payment due:", "28 December 2026"),
    ],
    "party_label": "Invoice to:",
    "buyer_lines": ["Moorside Events Ltd (SAMPLE)", "12 Example Row, York YO1 7HH"],
    "table_head": ["Item", "Description", "Quantity", "Price", "VAT", "Total"],
    "rows": [
        [
            f"P-{100 + i}",
            it["desc"],
            str(it["qty"]),
            "£" + num_en(it["price"]),
            f"{it['rate']}%",
            "£" + num_en(it["qty"] * it["price"]),
        ]
        for i, it in enumerate(items, 1)
    ],
    "totals": [("Net total", "£" + num_en(net), False)]
    + [(f"VAT ({rate}%)", "£" + num_en(taxes[rate]), False) for rate in bases]
    + [("Amount due", "£" + num_en(gross), True)],
    "notes": ["Thank you for your business."],
    "footer": "SAMPLE DOCUMENT FOR SOFTWARE TESTING ONLY. Companies, VAT numbers and amounts are made up.",
}
answer = {
    "purpose": ["ocr", "extraction"],
    "heldout": True,
    "language": "en",
    "country": "GB",
    "currency": "GBP",
    "doc_type": "invoice",
    "fields": {
        "number": {
            "value": "PPW/2026/118",
            "printed": "PPW/2026/118",
            "original_label": "Invoice Number",
        },
        "date": {
            "value": "2026-11-28",
            "printed": "28 November 2026",
            "original_label": "Date of issue",
        },
        "due_date": {
            "value": "2026-12-28",
            "printed": "28 December 2026",
            "original_label": "Payment due",
        },
        "seller_name": {"value": "Pennine Print Works Ltd (SAMPLE)"},
        "seller_tax_id": {
            "value": SELLER_GB2,
            "type": "GB_VAT",
            "original_label": "VAT No.",
        },
        "buyer_name": {
            "value": "Moorside Events Ltd (SAMPLE)",
            "original_label": "Invoice to",
        },
        "subtotal": {
            "value": net,
            "printed": "£" + num_en(net),
            "original_label": "Net total",
        },
        "total": {
            "value": gross,
            "printed": "£" + num_en(gross),
            "original_label": "Amount due",
        },
    },
    "tax_lines": [
        {
            "type": "VAT",
            "name": "VAT",
            "rate": rate,
            "base": bases[rate],
            "amount": taxes[rate],
            "original_label": f"VAT ({rate}%)",
        }
        for rate in bases
    ],
    "line_items": items_answer(items),
    "must_read": ["PPW/2026/118", SELLER_GB2, num_en(gross), num_en(net), "November"],
}
KEY |= build("uk", "uk-invoice-2", spec, answer, photo=True, seed=22)

# ===== India (English): re-made by _generate_india.py with check-digit-valid GSTINs ===============
subprocess.run(
    [sys.executable, str(HERE / "_generate_india.py"), str(HERE / "india")], check=True
)
india_answers_file = HERE / "india" / "_answers.json"
india = json.loads(india_answers_file.read_text())
india_answers_file.unlink()
INDIA_BUYER = {"sales_invoice": "Bluewave Retail LLP (SAMPLE)"}


def india_entry(name, e):
    kind = (
        "digital_pdf"
        if name.endswith(".pdf") and "scanned-invoice." not in name
        else ("scan_jpg" if name.endswith(".jpg") else "scan_pdf")
    )
    is_receipt = e["type"] == "payment_receipt"
    seller = e.get("vendor") or (
        "Demo Ledger Pvt Ltd"
        if e["type"] == "sales_invoice"
        else "Sunrise Stationery Traders (SAMPLE)"
    )
    seller_gstin = e.get("vendor_gstin") or e.get("seller_gstin") or "27AAKFS9876Q1ZT"
    buyer_gstin = e.get("buyer_gstin") or e.get("customer_gstin") or "27AABCD1234E1Z8"
    tax_lines = [
        {
            "type": t.upper(),
            "name": t.upper(),
            "amount": e[t],
            "base": e.get("taxable_value"),
        }
        for t in ("cgst", "sgst", "igst")
        if e.get(t)
    ]
    fields = {
        "number": {"value": e.get("invoice_number") or e.get("receipt_number")},
        "date": {"value": e.get("invoice_date") or e.get("receipt_date")},
        "seller_name": {"value": seller},
        "buyer_name": {"value": INDIA_BUYER.get(e["type"], "Demo Ledger Pvt Ltd")},
        "seller_tax_id": {"value": seller_gstin, "type": "IN_GSTIN"},
        "buyer_tax_id": {"value": buyer_gstin, "type": "IN_GSTIN"},
        "total": {"value": e.get("total") or e.get("amount")},
    }
    if e["type"] == "purchase_invoice" and "scanned" not in name:
        fields["due_date"] = {"value": "2026-12-20", "printed": "20-12-2026"}
    if not is_receipt:
        fields["subtotal"] = {"value": e["taxable_value"]}
    else:
        fields["against_invoice"] = {"value": e["against_invoice"]}
    twin = "india/sample-scanned-invoice-digital.pdf" if kind != "digital_pdf" else None
    return {
        "kind": kind,
        "twin": twin,
        "purpose": ["ocr", "extraction"],
        "language": "en",
        "country": "IN",
        "currency": "INR",
        "doc_type": "payment_receipt" if is_receipt else "invoice",
        "fields": fields,
        "tax_lines": tax_lines,
        "line_items_count": e.get("line_items", 0),
        "must_read": [
            fields["number"]["value"],
            seller_gstin,
            f"{fields['total']['value']:,.2f}",
        ],
        "note": "Indian sample, re-made in the L1 rework with made-up GSTINs that pass the format and "
        "check-digit rules (not registered).",
    }


india["sample-scanned-invoice-digital.pdf"] = india["sample-scanned-invoice.jpg"]
for name, e in india.items():
    KEY[f"india/{name}"] = india_entry(name, e)

(HERE / "answer_key.json").write_text(
    json.dumps(KEY, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
print(f"Made {len(KEY)} files with answers in {HERE}")
