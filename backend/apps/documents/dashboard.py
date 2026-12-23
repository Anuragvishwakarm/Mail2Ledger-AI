"""
Dashboard numbers for one month, from the invoice values found (D5), corrected by the user.

A document counts in the month of its invoice date; without a date, the day it was imported.
Purchases / sales need the document type; "Invoice" (direction not known yet) is shown apart.
"""

from datetime import date

from .models import Document, DocumentStatus

TAXES = ("cgst", "sgst", "igst", "cess")


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def _doc_date(doc) -> date:
    text = (doc.extraction.data or {}).get("date")
    if text:
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    return doc.created_at.date()


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def build(user, month: date) -> dict:
    start = _month_start(month)
    months = [_add_months(start, -i) for i in range(5, -1, -1)]  # 6 months, oldest first
    series = {m: {"purchases": 0.0, "sales": 0.0} for m in months}
    totals = {
        "purchases": 0.0,
        "sales": 0.0,
        "gst_paid": 0.0,
        "gst_collected": 0.0,
        "receipts": 0.0,
        "unknown_invoices": 0.0,
    }
    counts = {"purchase_invoice": 0, "sales_invoice": 0, "invoice": 0, "payment_receipt": 0}
    vendors: dict[str, float] = {}
    customers: dict[str, float] = {}

    docs = Document.objects.filter(user=user, extraction__isnull=False).select_related("extraction")
    for doc in docs:
        data = doc.extraction.data or {}
        m = _month_start(_doc_date(doc))
        total = _num(data.get("total"))
        tax = sum(_num(data.get(k)) for k in TAXES)
        kind = doc.document_type
        if m in series and kind == "purchase_invoice":
            series[m]["purchases"] += total
        if m in series and kind == "sales_invoice":
            series[m]["sales"] += total
        if m != start:
            continue
        if kind in counts:
            counts[kind] += 1
        if kind == "purchase_invoice":
            totals["purchases"] += total
            totals["gst_paid"] += tax
            name = data.get("seller_name") or data.get("seller_gstin") or "Unknown"
            vendors[name] = vendors.get(name, 0) + total
        elif kind == "sales_invoice":
            totals["sales"] += total
            totals["gst_collected"] += tax
            name = data.get("buyer_name") or data.get("buyer_gstin") or "Unknown"
            customers[name] = customers.get(name, 0) + total
        elif kind == "payment_receipt":
            totals["receipts"] += total
        elif kind == "invoice":
            totals["unknown_invoices"] += total

    status_counts = {
        s: Document.objects.filter(user=user, status=s).count()
        for s in (DocumentStatus.NEEDS_REVIEW, DocumentStatus.APPROVED, DocumentStatus.FAILED)
    }
    status_counts["in_progress"] = Document.objects.filter(
        user=user, status__in=[DocumentStatus.WAITING, DocumentStatus.READING, DocumentStatus.TEXT_READY]
    ).count()

    def top(d):
        return [{"name": k, "total": round(v, 2)} for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:5]]

    return {
        "month": start.strftime("%Y-%m"),
        "totals": {k: round(v, 2) for k, v in totals.items()}
        | {"net_gst": round(totals["gst_collected"] - totals["gst_paid"], 2)},
        "counts": counts,
        "status_counts": status_counts,
        "top_vendors": top(vendors),
        "top_customers": top(customers),
        "months": [
            {"month": m.strftime("%Y-%m"), "purchases": round(v["purchases"], 2), "sales": round(v["sales"], 2)}
            for m, v in series.items()
        ],
    }
