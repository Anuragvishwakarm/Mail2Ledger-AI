# L4 report: tax lines, tax ID checks, possible duplicates

Built and tested in the cloud on 15 Dec 2026. Nothing is approved automatically. Nothing is sent outside
your PC. The Gmail connection is not touched. All settings still come from `backend\.env` (no new
settings were needed).

## 1. Files changed

**New (backend)**
| File | What it does |
|---|---|
| `apps/documents/rules/taxes.json` | Tax types you can edit: CGST, SGST, UTGST, IGST, Cess, VAT (MwSt / USt / TVA), GST, HST, PST, QST, Other, plus the printed words for each |
| `apps/documents/tax_ids.py` | Offline tax ID checks: GSTIN, DE, AT, CH, GB, CA, FR. Format / check digit / official register = not checked |
| `apps/documents/duplicates.py` | Possible duplicate: same seller + number + total as an older document of the same user. Flag only |
| `apps/documents/migrations/0012_duplicate_of.py` | Adds one field (`duplicate_of`) |
| `apps/documents/tests/test_taxes_l4.py` | 31 new tests |

**Changed (backend)**: `extraction.py` (tax lines, all tax IDs, checks for every country, row-number and
item-code fixes; rules version 3), `rules/__init__.py` (reads taxes.json), `models.py`, `jobs.py`,
`services.py`, `serializers.py`, `management/commands/describe_documents.py`.

**Changed (frontend)**: `components/documents/review-panel.tsx` (Taxes table, Seller / Buyer tax ID with
check result, duplicate box), `components/documents/documents-view.tsx` ("Possible duplicate" in the list),
`types/api.ts`, `tests/documents.test.tsx` (4 new tests).

**Evaluation**: `samples/_generate_l4.py` + 9 new sample files (3 new invoices, digital + scan),
`answer_key.json` (48 files), `evaluate.py` (scores the app's tax lines and tax IDs), `taxid_checks.py`
(Austria), `tests/test_answer_key.py`, `TAX_ID_VALIDATION.md`, reports `l4-after.md`,
`before/l4-before.md`.

**Docs**: `DOCUMENT_PIPELINE.md`, `API_DOCUMENTATION.md`, `DATABASE_SCHEMA.md`, this report.

## 2. Dependencies added
None. (python-stdnum was used only in the cloud to compare the tax ID rules; it is not needed by the app.)

## 3. Database migrations
`documents.0012_duplicate_of`: adds `duplicate_of` (empty for old rows). No data is changed or deleted.
Tax lines and tax IDs are stored inside the existing `data` field. Old documents are shown with tax
lines made from their CGST / SGST / IGST / Cess values; `python manage.py describe_documents` adds tax
ID checks and duplicate flags to them without changing values or approvals.

## 4. Automated tests (cloud)
- Backend: 280 passed (249 + 31 new), ruff clean, no missing migrations.
- Frontend: 59 passed (55 + 4 new), typecheck + lint clean.
- Evaluation: 211 passed.
- Tax ID rules compared with python-stdnum on 140,000 random numbers (7 countries): no difference.
- Real app in a browser (cloud): German gross invoice, its scan (flagged as duplicate with a link),
  Quebec GST + QST, UK two VAT rates, Austrian invoice (wrong check digit warned).

## 5. Accuracy (48 sample files, by-language OCR; before = the L3 app)

| Score | Before (L3) | After (L4) |
|---|---|---|
| Tax lines (type + rate + amount) | 9/65 (14%) | 65/65 (100%) |
| Tax IDs read correctly | 12/58 (21%) | 58/58 (100%) |
| Important fields | 300/300 | 300/300 |
| Currency / Country | 45/45 / 45/45 | 45/45 / 45/45 |
| Line item count | 44/44 | 44/44 |
| India | 100% | 100% |

**New untuned test invoices (L4)**, written before their results were seen; the rules were not changed
for them: UK with two VAT rates (20 % and 5 %, "VAT @ 20% on £400.00"), Quebec with GST 5 % + QST
9.975 %, and a German invoice with gross prices ("enthaltene MwSt."). All values correct, digital and scan.

**Please note (honest limits)**
- The tax lines and tax IDs of the L1-L3 samples were known while writing the rules (they were the
  L1 target), so the 3 new invoices are the fair test. One rule was added after looking at an L3 sample:
  the rate printed before the tax name ("zzgl. 20 % USt.", Austria).
- The Austrian sample's UID has a wrong check digit by mistake (L3 generator). The app correctly warns;
  it is kept as a test.
- "Official register: not checked" for every country: that needs an online service, which we do not use.
- Excel still has the old columns; the Tax lines sheet and Country / Tax ID columns are L6.

## 6. Windows PowerShell steps
See the message with this report.
