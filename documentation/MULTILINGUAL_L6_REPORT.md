# L6 report: Excel / CSV for every country + final multilingual report

Built and tested in the cloud on 15 Dec 2026. Nothing is approved automatically. Nothing is sent outside
your PC. The Gmail connection is not touched. No new settings were needed, and no values are hard-coded:
the tax columns come from the editable file `rules/taxes.json`.

## What you get

**Excel now has 3 sheets: Documents, Line items, Tax lines.**

- **Documents**: every old column is still there, with the same title and in the same order. That
  includes Seller GSTIN, Buyer GSTIN, CGST, SGST, IGST and Cess, so your Indian sheets and imports keep
  working. New columns:

| New column | Example |
|---|---|
| Country, Language | AT, de |
| Seller tax ID / Buyer tax ID | ATU12345676 |
| Seller / Buyer tax ID type | UID (Austria VAT number) |
| Seller / Buyer tax ID check | format OK; check digit wrong; official register not checked |
| VAT, GST, HST, PST, QST, Other tax | one column per tax type in `taxes.json` without an Indian column |
| Total tax | 86.00 (UK invoice: VAT 20 % 80.00 + VAT 5 % 6.00) |
| Tax included in prices | Yes / No / Partly ("inkl. MwSt." invoices) |
| Possible duplicate | Possible duplicate of rechnung.pdf |

- **Tax lines** (new sheet): one row for each tax line, with these columns: number, date, seller, buyer,
  country, tax type, tax name, as printed, rate %, on amount, tax amount, included in prices, currency.
- **Line items**: one new column, Currency.
- **CSV**: a new choice, "CSV: one row per tax line".
- **Amounts are never converted to INR.** Each row is in its own currency (EUR, GBP, CAD, INR).
  Filter by Currency before you add up.
- The English translation from L5 is not exported. Only original values go into Excel.

## 1. Files changed

| File | Change |
|---|---|
| `backend/apps/documents/export.py` | New columns, tax columns built from `taxes.json`, Tax lines sheet, CSV `taxes`; old documents get tax lines from CGST / SGST / IGST / Cess |
| `backend/apps/documents/serializers.py` | Export accepts `table=taxes` |
| `backend/apps/documents/views.py` | CSV file name `mail2ledger-tax-lines-<time>.csv` |
| `backend/apps/documents/tests/test_export_l6.py` | 9 new tests |
| `backend/apps/documents/tests/test_extraction.py` | Excel now has 3 sheets |
| `frontend/components/documents/export-bar.tsx` | New choice "CSV: one row per tax line" |
| `frontend/types/api.ts`, `frontend/tests/documents.test.tsx` | Same; test extended |
| `documentation/DOCUMENT_PIPELINE.md`, `API_DOCUMENTATION.md`, this report | Docs |

## 2. Dependencies added
None.

## 3. Database migrations
None. Excel is made from the values that are already stored.

## 4. Automated tests (cloud)
- Backend: 298 passed (289 + 9 new). ruff is clean and no migrations are missing.
- Frontend: 62 passed (the export test now also checks the tax-lines CSV). Typecheck and lint are clean.
- Evaluation: 211 passed. Nothing changed there.
- The new tests check:
  - Every old column title stays, in the same order.
  - There is one column for each tax type in the file.
  - UK has two VAT rates, Quebec has GST + QST, the Austrian tax ID has a wrong check digit, and an Indian document read before L4.
  - Tax included in the price.
  - The duplicate column.
  - No formulas in any sheet.
  - Each user sees only their own data.

## 5. Accuracy of the Excel file

I read all 48 sample files through the app in the cloud (digital, scans and photos), downloaded the
Excel file and compared it with the answer key. French was not checked, because French is OCR-only by
your decision, which leaves 45 files.

| Checked in the Excel file | Result |
|---|---|
| Country | 45/45 |
| Currency | 45/45 |
| Total | 45/45 |
| Tax lines sheet (type + rate + amount) | 45/45 |
| Total tax | 45/45 |
| Seller tax ID | 45/45 |
| Tax ID check (check digit right / wrong as expected) | 45/45 |

Extraction itself did not change in L6, so the L5 accuracy still holds.

**Please note (honest limits)**
- **The Dashboard still adds every currency together.** It was built for India (INR only), so it
  would add EUR and GBP totals to INR. Excel is right, but the Dashboard is not yet. This is
  outside L6. I suggest fixing it next, by showing the totals per currency.
- "Official register: not checked" for every tax ID, because that needs an online service.
- The "GST %" title in the Line items sheet was kept so that old imports work. For German, UK and
  Canadian invoices, it holds the VAT / GST rate of the line.

## 6. Final multilingual summary (L1 to L6)

| Milestone | What it added | Result on the samples |
|---|---|---|
| L1 | Sample invoices (IN, UK, CA, DE, FR-OCR), answer key, evaluation script | Baseline: fields 63 %, German umlauts lost |
| L2 | OCR comparison; the by-language engine chosen | German accented words 0 % → about 90 %; English unchanged; about 1.08x slower overall |
| L3 | Language files, country from evidence (never from language), number / date / currency rules | Fields 243/243, currency 36/36, country 36/36 |
| L4 | Tax lines, editable tax types, tax ID checks (7 countries), duplicate flag | Tax lines 65/65, tax IDs 58/58 |
| L5 | Original label + value under each field; optional offline German → English for item descriptions | Extraction unchanged |
| L6 | Excel / CSV for every country, Tax lines sheet | Excel 45/45 on every check |

**These rules held all the way through:**
- Originals are always kept.
- Numbers, IDs, names, dates and amounts are never translated.
- There is no currency conversion.
- Nothing is approved automatically.
- Everything runs offline after the one-time model downloads.
- Gmail stays read-only.
- Every setting is in `backend\.env`.

## 7. Windows PowerShell steps
See the message with this report.
