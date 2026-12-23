"""Indian sample invoices for the L1 evaluation (copy of the D-milestone generator, with
GSTINs that pass the check digit). Run: python evaluation/samples/_generate_india.py evaluation/samples/india
"""

"""Make synthetic SAMPLE invoices (made-up companies) for testing Mail2Ledger AI."""

import json
import random
import sys
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
W, H = A4


def money(v):
    return f"{v:,.2f}"


def inr_words_stub(v):
    return f"Rupees {money(v)} only"


def invoice_pdf(path, d):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(d["title"])
    # Watermark
    c.saveState()
    c.setFillColor(colors.Color(0.85, 0.85, 0.85))
    c.setFont("Helvetica-Bold", 60)
    c.translate(W / 2, H / 2)
    c.rotate(35)
    c.drawCentredString(0, 0, "SAMPLE")
    c.restoreState()

    y = H - 20 * mm
    c.setFont("Helvetica-Bold", 16)
    c.drawString(15 * mm, y, d["seller"]["name"])
    c.setFont("Helvetica", 9)
    for line in d["seller"]["address"]:
        y -= 4.5 * mm
        c.drawString(15 * mm, y, line)
    y -= 4.5 * mm
    c.drawString(
        15 * mm, y, f"GSTIN: {d['seller']['gstin']}    State: {d['seller']['state']}"
    )

    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(W - 15 * mm, H - 20 * mm, d["heading"])
    c.setFont("Helvetica", 9)
    ry = H - 27 * mm
    for k, v in d["meta"]:
        c.drawRightString(W - 50 * mm, ry, k)
        c.drawRightString(W - 15 * mm, ry, v)
        ry -= 4.5 * mm

    y -= 10 * mm
    c.line(15 * mm, y, W - 15 * mm, y)
    y -= 6 * mm
    c.setFont("Helvetica-Bold", 9)
    c.drawString(15 * mm, y, d["party_label"])
    c.setFont("Helvetica", 9)
    y -= 4.5 * mm
    c.drawString(15 * mm, y, d["buyer"]["name"])
    for line in d["buyer"]["address"]:
        y -= 4.5 * mm
        c.drawString(15 * mm, y, line)
    y -= 4.5 * mm
    c.drawString(
        15 * mm, y, f"GSTIN: {d['buyer']['gstin']}    State: {d['buyer']['state']}"
    )

    if d.get("items"):
        y -= 10 * mm
        cols = [15, 25, 95, 117, 132, 152, 168]
        heads = ["#", "Description", "HSN/SAC", "Qty", "Rate", "GST %", "Amount"]
        c.setFillColor(colors.Color(0.92, 0.92, 0.95))
        c.rect(15 * mm, y - 2 * mm, W - 30 * mm, 7 * mm, fill=1, stroke=0)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 9)
        for x, h in zip(cols, heads, strict=True):
            if h in ("Qty", "Rate", "GST %", "Amount"):
                c.drawRightString(
                    (x + 13) * mm if h != "Amount" else (W - 17 * mm), y, h
                )
            else:
                c.drawString(x * mm, y, h)
        c.setFont("Helvetica", 9)
        for i, it in enumerate(d["items"], 1):
            y -= 7 * mm
            c.drawString(15 * mm, y, str(i))
            c.drawString(25 * mm, y, it["desc"])
            c.drawString(95 * mm, y, it["hsn"])
            c.drawRightString(130 * mm, y, str(it["qty"]))
            c.drawRightString(145 * mm, y, money(it["rate"]))
            c.drawRightString(165 * mm, y, f"{it['gst']}%")
            c.drawRightString(W - 17 * mm, y, money(it["qty"] * it["rate"]))
        y -= 4 * mm
        c.line(15 * mm, y, W - 15 * mm, y)

    y -= 8 * mm
    for k, v, bold in d["totals"]:
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 10 if bold else 9)
        c.drawRightString(W - 55 * mm, y, k)
        c.drawRightString(W - 17 * mm, y, v)
        y -= 5.5 * mm

    y -= 4 * mm
    c.setFont("Helvetica", 9)
    for line in d.get("notes", []):
        c.drawString(15 * mm, y, line)
        y -= 4.5 * mm

    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(colors.red)
    c.drawCentredString(
        W / 2,
        12 * mm,
        "SAMPLE DOCUMENT FOR SOFTWARE TESTING ONLY. Companies, GSTINs and amounts are made up.",
    )
    c.showPage()
    c.save()


ME = {
    "name": "Demo Ledger Pvt Ltd",
    "address": ["Office 4, Sample Business Park", "Andheri East, Mumbai 400069"],
    "gstin": "27AABCD1234E1Z8",
    "state": "Maharashtra (27)",
}
SUPPLIER = {
    "name": "Sunrise Stationery Traders (SAMPLE)",
    "address": ["12 Example Market Road", "Pune 411001, Maharashtra"],
    "gstin": "27AAKFS9876Q1ZT",
    "state": "Maharashtra (27)",
}
CUSTOMER = {
    "name": "Bluewave Retail LLP (SAMPLE)",
    "address": ["88 Test Avenue, Indiranagar", "Bengaluru 560038, Karnataka"],
    "gstin": "29AAQFB4321K1Z6",
    "state": "Karnataka (29)",
}
PRINTER = {
    "name": "Greenleaf Print House (SAMPLE)",
    "address": ["7 Placeholder Lane, Thane West", "Thane 400601, Maharashtra"],
    "gstin": "27AAGFG5555P1ZR",
    "state": "Maharashtra (27)",
}

answers = {}

# 1. Purchase invoice, same state: CGST + SGST
items = [
    {
        "desc": "A4 Copier Paper 75 GSM (box of 5 reams)",
        "hsn": "4802",
        "qty": 10,
        "rate": 1250.00,
        "gst": 12,
    },
    {
        "desc": "Ball Pens Blue (pack of 50)",
        "hsn": "9608",
        "qty": 4,
        "rate": 450.00,
        "gst": 18,
    },
    {
        "desc": "Box Files Lever Arch",
        "hsn": "4820",
        "qty": 20,
        "rate": 95.00,
        "gst": 18,
    },
]
taxable = sum(i["qty"] * i["rate"] for i in items)
tax = sum(i["qty"] * i["rate"] * i["gst"] / 100 for i in items)
cgst = sgst = round(tax / 2, 2)
total = round(taxable + cgst + sgst, 2)
invoice_pdf(
    OUT / "sample-purchase-invoice.pdf",
    {
        "title": "Sample purchase invoice",
        "heading": "TAX INVOICE",
        "seller": SUPPLIER,
        "buyer": ME,
        "party_label": "Bill To:",
        "meta": [
            ("Invoice No:", "SST/2026-27/0418"),
            ("Invoice Date:", "05-12-2026"),
            ("Due Date:", "20-12-2026"),
            ("Place of Supply:", "Maharashtra (27)"),
        ],
        "items": items,
        "totals": [
            ("Taxable Value", money(taxable), False),
            ("CGST", money(cgst), False),
            ("SGST", money(sgst), False),
            ("Grand Total (INR)", money(total), True),
        ],
        "notes": [
            f"Amount in words: {inr_words_stub(total)}",
            "Bank: Example Bank, A/c 000111222333, IFSC EXMP0001234",
        ],
    },
)
answers["sample-purchase-invoice.pdf"] = {
    "type": "purchase_invoice",
    "invoice_number": "SST/2026-27/0418",
    "invoice_date": "2026-12-05",
    "vendor": SUPPLIER["name"],
    "vendor_gstin": SUPPLIER["gstin"],
    "buyer_gstin": ME["gstin"],
    "taxable_value": taxable,
    "cgst": cgst,
    "sgst": sgst,
    "igst": 0,
    "total": total,
    "line_items": len(items),
}

# 2. Sales invoice, other state: IGST
items2 = [
    {
        "desc": "Bookkeeping service - November 2026",
        "hsn": "998222",
        "qty": 1,
        "rate": 18000.00,
        "gst": 18,
    },
    {
        "desc": "GST return filing (GSTR-1, GSTR-3B)",
        "hsn": "998231",
        "qty": 2,
        "rate": 2500.00,
        "gst": 18,
    },
]
taxable2 = sum(i["qty"] * i["rate"] for i in items2)
igst2 = round(taxable2 * 0.18, 2)
total2 = taxable2 + igst2
invoice_pdf(
    OUT / "sample-sales-invoice.pdf",
    {
        "title": "Sample sales invoice",
        "heading": "TAX INVOICE",
        "seller": ME,
        "buyer": CUSTOMER,
        "party_label": "Bill To:",
        "meta": [
            ("Invoice No:", "DLP/INV/2026/1107"),
            ("Invoice Date:", "01-12-2026"),
            ("Place of Supply:", "Karnataka (29)"),
        ],
        "items": items2,
        "totals": [
            ("Taxable Value", money(taxable2), False),
            ("IGST @18%", money(igst2), False),
            ("Grand Total (INR)", money(total2), True),
        ],
        "notes": [
            f"Amount in words: {inr_words_stub(total2)}",
            "Payment terms: 15 days",
        ],
    },
)
answers["sample-sales-invoice.pdf"] = {
    "type": "sales_invoice",
    "invoice_number": "DLP/INV/2026/1107",
    "invoice_date": "2026-12-01",
    "customer": CUSTOMER["name"],
    "seller_gstin": ME["gstin"],
    "customer_gstin": CUSTOMER["gstin"],
    "taxable_value": taxable2,
    "cgst": 0,
    "sgst": 0,
    "igst": igst2,
    "total": total2,
    "line_items": len(items2),
}

# 3. Payment receipt for the purchase invoice
invoice_pdf(
    OUT / "sample-payment-receipt.pdf",
    {
        "title": "Sample payment receipt",
        "heading": "PAYMENT RECEIPT",
        "seller": SUPPLIER,
        "buyer": ME,
        "party_label": "Received From:",
        "meta": [
            ("Receipt No:", "SST/RCPT/0291"),
            ("Receipt Date:", "08-12-2026"),
            ("Against Invoice:", "SST/2026-27/0418"),
        ],
        "items": [],
        "totals": [("Amount Received (INR)", money(total), True)],
        "notes": [
            "Payment Mode: NEFT",
            "UTR / Reference No: EXMPN26342001875",
            f"Amount in words: {inr_words_stub(total)}",
            "Thank you for your payment.",
        ],
    },
)
answers["sample-payment-receipt.pdf"] = {
    "type": "payment_receipt",
    "receipt_number": "SST/RCPT/0291",
    "receipt_date": "2026-12-08",
    "against_invoice": "SST/2026-27/0418",
    "amount": total,
    "payment_mode": "NEFT",
    "reference": "EXMPN26342001875",
}

# 4. Scanned-looking invoice (image + image-only PDF)
items4 = [
    {
        "desc": "Visiting cards printing (500 pcs)",
        "hsn": "4911",
        "qty": 3,
        "rate": 650.00,
        "gst": 18,
    },
    {
        "desc": "Letterhead printing A4 (1000 pcs)",
        "hsn": "4911",
        "qty": 1,
        "rate": 3200.00,
        "gst": 18,
    },
]
taxable4 = sum(i["qty"] * i["rate"] for i in items4)
half4 = round(taxable4 * 0.09, 2)
total4 = taxable4 + 2 * half4
clean = (
    OUT / "sample-scanned-invoice-digital.pdf"
)  # kept as the digital twin of the scan
invoice_pdf(
    clean,
    {
        "title": "Sample scanned invoice",
        "heading": "TAX INVOICE",
        "seller": PRINTER,
        "buyer": ME,
        "party_label": "Bill To:",
        "meta": [
            ("Invoice No:", "GPH-2026-0733"),
            ("Invoice Date:", "03-12-2026"),
            ("Place of Supply:", "Maharashtra (27)"),
        ],
        "items": items4,
        "totals": [
            ("Taxable Value", money(taxable4), False),
            ("CGST @9%", money(half4), False),
            ("SGST @9%", money(half4), False),
            ("Grand Total (INR)", money(total4), True),
        ],
        "notes": [f"Amount in words: {inr_words_stub(total4)}"],
    },
)
pdf = pdfium.PdfDocument(str(clean))
img = pdf[0].render(scale=200 / 72).to_pil().convert("L")
pdf.close()
random.seed(7)
img = img.rotate(1.6, resample=Image.BICUBIC, expand=True, fillcolor=245)
px = img.load()
w, h = img.size
for _ in range(w * h // 60):  # speckle noise like a photocopy
    x, y = random.randrange(w), random.randrange(h)
    px[x, y] = random.choice((90, 140, 200))
img = img.filter(ImageFilter.GaussianBlur(0.7)).point(
    lambda v: min(255, int(v * 0.93 + 12))
)
img.save(OUT / "sample-scanned-invoice.jpg", quality=62)
img.convert("RGB").save(OUT / "sample-scanned-invoice.pdf", resolution=200)
answers["sample-scanned-invoice.jpg"] = answers["sample-scanned-invoice.pdf"] = {
    "type": "purchase_invoice",
    "invoice_number": "GPH-2026-0733",
    "invoice_date": "2026-12-03",
    "vendor": PRINTER["name"],
    "vendor_gstin": PRINTER["gstin"],
    "buyer_gstin": ME["gstin"],
    "taxable_value": taxable4,
    "cgst": half4,
    "sgst": half4,
    "igst": 0,
    "total": total4,
    "line_items": len(items4),
}

(OUT / "_answers.json").write_text(
    json.dumps(answers, indent=2)
)  # read by _generate.py, then removed
print(json.dumps(answers, indent=1))
