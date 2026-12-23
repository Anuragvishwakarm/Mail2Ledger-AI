# Milestone L3 report: language files, country rules, number and date formats (2026-12-15)

## In short

- The app now reads **German and English invoices from India, the UK, Canada, Germany and Austria**.
  On all 39 sample files, important fields went from **63% to 100%** correct, currency from **53% to 100%**,
  and the country is found on **36 of 36** invoices. **Indian results are unchanged (100%).**
- The country comes **only from evidence on the invoice** (tax ID, currency, address, tax names),
  **never from the language**. Tested with a German invoice from **Austria** and an English invoice
  from **Germany**: both got the right country.
- Values that can be read two ways are **marked yellow**, for example the Canadian date 05/12/2026
  (5 December or May 12?). If the country is not sure, you choose it on the review screen, and the values
  are read again with that country's rules.
- German scans now use the **by-language OCR** you approved in L2 (ä ö ü ß on German pages, other pages
  exactly as before).
- Not in L3 (comes in L4): VAT / MwSt / GST / HST / PST tax lines and tax ID checks outside India.

## What changed for you

| Where | What you see |
|---|---|
| Review screen | A line with **Language** (a hint) and **Country** (from the invoice). "Not sure - please choose" in yellow when the evidence is missing or disagrees. |
| Review screen | Yellow "Please check" items for a date that can be read two ways, an unclear number style (1.234), an unclear currency ("$" with no country) or an unclear country. Correcting the value removes the mark. |
| Approve selected | Documents with yellow marks are **not** approved in bulk. Nothing is ever approved automatically. |
| Currency | An ISO code (INR, EUR, GBP, CAD, USD, CHF). A "$" is CAD only with Canadian evidence. The app no longer writes INR when it does not know. Amounts are never converted. |
| Numbers | 1,234.56 and 1.234,56 and 1,08,300.00 are all read correctly. Fixed: "234,88" was read as 23488. |
| Scans | German pages: 12 to 13.5 s per page on your laptop (L2 numbers). Other pages: same as before. |
| Rule files | `backend\apps\documents\rules\languages\en.json`, `de.json` and `rules\countries\*.json`. You can add a label wording there (restart the worker after a change). |

## Accuracy (cloud, 39 sample files, by-language OCR)

"Before" is the app as you have it now (easier-use version + L2); "after" is L3.
Both read exactly the same text.

| Score | Before | After |
|---|---|---|
| Important fields (number, dates, seller, buyer, subtotal, total) | 152/243 (63%) | **243/243 (100%)** |
| Currency (ISO code) | 19/36 (53%) | **36/36 (100%)** |
| Country (from evidence) | not available | **36/36 (100%)** |
| Line items found | 25/35 (71%) | **35/35 (100%)** |
| Tax lines | 9/50 (Indian GST only) | 9/50 (L4) |
| Tax IDs | 12/43 (GSTIN only) | 12/43 (L4) |
| India (all scores) | 100% | **100%** |
| Failures caused by OCR | 0 | 0 |

**New test invoices (made for L3 and run once; the rules were not changed after seeing them):**

| Invoice | Tests | Important fields | Currency | Country | Line items |
|---|---|---|---|---|---|
| Austria, German language (3 files) | German must not mean Germany | 0/21 → 21/21 | 3/3 → 3/3 | AT 3/3 | 0/3 → 3/3 |
| Germany, English language (3 files) | English must not mean UK or India | 18/21 → 21/21 | 3/3 → 3/3 | DE 3/3 | 3/3 → 3/3 |
| Canada (Alberta), date 05/12/2026 (3 files) | "$" and a date that can be read two ways | 18/18 → 18/18 | 0/3 → 3/3 | CA 3/3 | 3/3 → 3/3 |

Yellow marks: the date on the 3 Canadian files, as expected. **No yellow marks on the other 36 files.**

Full tables: `evaluation\reports\l3-after.md` (after) and `evaluation\reports\before\l3-before.md` (before).

### Please note (honest limits)

- The two "held-out" invoices from L2 (German de-rechnung-2, UK uk-invoice-2) are **not unseen any
  more**: the L1 report named their missing labels (Zahlungsziel, Date of issue, Net total), and I added
  those words. That is why I made the 3 new test invoices above; they are the fair test.
- All samples are made up by me. Real invoices have more variety. 5 to 10 of your own real invoices
  (German, UK, Canadian) would give a truer score.
- Language detection is only a hint. It is saved, but never used for the country.

## The 6 required points

1. **Files changed**
   - New (backend): `apps/documents/rules/` (`__init__.py`, `languages/en.json`, `languages/de.json`,
     `countries/IN, DE, AT, CH, GB, CA, US, FR .json`), `formats.py` (numbers, dates, currency),
     `country.py` (country from evidence, language hint), `reading/ocr_multilingual.py` (by-language OCR),
     `management/commands/describe_documents.py`, `migrations/0011_multilingual_fields.py`,
     `tests/test_multilingual.py`.
   - Changed (backend): `extraction.py` (uses the rule files, country, formats, originals, yellow marks;
     version 2), `jobs.py`, `services.py` (choose country; bulk approve skips yellow), `views.py`
     (`PUT /documents/{id}/country/`), `serializers.py`, `models.py`, `reading/layout.py` (German labels
     and table headers, 1.234,56 numbers), `reading/ocr.py` (`OCR_ENGINE`), `download_ocr_models.py`,
     `config/settings/base.py`, `.env.example`.
   - Changed (frontend): `components/documents/review-panel.tsx` (language and country line, yellow marks),
     `hooks/useDocuments.ts`, `services/documents.ts`, `types/api.ts`, 2 test files.
   - Evaluation: 3 new test invoices (`samples/_generate_l3.py`, 9 files, answer key now 39 files),
     `evaluate.py` scores the country too.
   - Docs: `DOCUMENT_PIPELINE.md`, `API_DOCUMENTATION.md`, `DATABASE_SCHEMA.md`, this report.
   - Not changed: Gmail connection, login, Excel export, existing data.
2. **Dependencies added:** none. Language detection uses `langdetect` (Apache-2.0), which OnnxTR already
   installed. The German OCR model (97 MB, Apache-2.0) is the one already downloaded in L2.
3. **Database migrations:** `documents.0011_multilingual_fields` only **adds** 7 fields (document:
   language, country, country_confidence, country_reasons, country_by_user; extraction: uncertain,
   originals). No data is changed or deleted. `python manage.py describe_documents` fills them once for
   your existing documents **without changing values, your corrections or approvals**.
4. **Automated tests (cloud):** backend **243 passed** (was 200; 43 new), frontend **55 passed** (was 53),
   evaluation **184 passed** (on your PC 183 passed + 1 skipped). Lint (ruff, eslint, TypeScript) clean.
5. **Accuracy report:** above, and `evaluation\reports\l3-after.md`.
6. **Windows PowerShell steps:** below.

## Windows PowerShell steps

1. Close the 3 app windows (backend, worker, website).
2. Unzip `Mail2Ledger-AI-L3.zip`. Copy everything inside its `Mail2Ledger-AI` folder into
   `D:\ANURAG\PROJECT\Mail2Ledger-AI` (choose "Replace"). Your `.env`, `backend\data` and `.venv` are not in the zip, so they stay.
3. Run:

```powershell
cd D:\ANURAG\PROJECT\Mail2Ledger-AI\backend
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py download_ocr_models
python manage.py describe_documents
python -m pytest -q
cd ..\frontend
npm test
cd ..
python -m pytest evaluation\tests -q -p no:django --noconftest
python evaluation\evaluate.py --ocr by-language --label l3-laptop
.\start-all.bat
```

4. Expected: `migrate` shows `Applying documents.0011_multilingual_fields... OK`; backend "243 passed";
   frontend "55 passed"; evaluation "183 passed, 1 skipped"; the report is
   `evaluation\reports\l3-laptop.md` (about 5 minutes).
5. Check in the app: email yourself these 3 sample files and import them from the Inbox:
   `evaluation\samples\at\at-rechnung-3.pdf`, `evaluation\samples\de\de-english-invoice-4.pdf`,
   `evaluation\samples\ca\ca-ab-invoice-3.pdf`. Open each one:
   - Austria: Language German, Country Austria. Germany-English: Language English, Country Germany.
   - Canada: the Date is yellow. Choose Country "United States": the date changes to 2026-05-12.
     Choose "Canada" again to go back.
6. Send me `evaluation\reports\l3-laptop.md` and tell me if the review screen looks right.

To switch the German OCR off: add `OCR_ENGINE=current` to `backend\.env` and restart the worker.
