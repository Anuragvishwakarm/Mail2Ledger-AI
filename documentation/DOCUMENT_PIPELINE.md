# Document reading and Excel export

Plan (approved 2026-12-08): https://claude.ai/artifact/Gp5skSVzuyvHifTYEbUqWF

| # | Milestone | Status |
| --- | --- | --- |
| D1 | Select emails and attachments | Done |
| D2 | Background worker + digital PDF text | Done |
| D3 | OCR for scans and photos (docTR models via OnnxTR) | Done |
| D4 | Layout understanding | Done |
| D5 | Transaction extraction + review | Next |
| D6 | Excel export | |
| D7 | Accuracy test, security, final testing | |

## D1: what it does

1. Inbox Preview: a checkbox on each email, a paperclip on emails with attachments, and the filter
   "Only emails with PDF or image attachments".
2. **Read selected** opens "Choose files to read": each selected email's attachments, with PDF and
   image files ticked. Word, Excel, ZIP and files over 20 MB are shown but cannot be chosen.
   "Also read the email text" saves the email itself, for invoices written inside the email.
3. **Save** downloads only the ticked files from Gmail (read-only), checks each one really is a PDF
   or image, and stores it encrypted. A file already saved (same content) is not saved again.
4. The **Documents** page lists the files with status, and lets you download or delete them.
   Status is "Waiting" until reading is added in D2.

## D2: what it does

1. Every imported file gets a job. `python manage.py run_worker` (a third PowerShell window) takes
   jobs one by one. Several workers can run at once (jobs are claimed with `SKIP LOCKED`).
2. **Digital PDFs**: the text and every word's position are read from the PDF itself (pdfplumber),
   so it is exact and takes milliseconds. Slanted watermarks such as "PAID" or "SAMPLE" are ignored.
3. **Email text**: HTML is turned into text, with table rows kept on one line (`Item | Amount`).
4. **Scans and photos** (a PDF with no text inside, JPG, PNG...): marked "Scanned: needs OCR" and stay
   Waiting until D3 adds OCR.
5. Status goes Waiting -> Reading -> **Text ready** (or **Failed** with a reason and a Retry button).
   Password-protected, damaged or over-50-page PDFs fail at once with a clear message. Unexpected
   errors are retried 3 times (after 30 s and 60 s). A job left running by a closed worker is put
   back after 15 minutes.
6. Click a file on the Documents page to see the page picture with a box around every word, and
   the text found. The list refreshes by itself while files are being read.

Settings in `backend\.env`: `DOCUMENT_MAX_PAGES` (example value 50), `WORKER_IDLE_SECONDS` (example value 2). Since L3.1 every setting must be in `.env`; there are no built-in defaults.

## D3: OCR (text detection + recognition)

- Engine: **OnnxTR** (Apache-2.0). It runs docTR's open-source models on ONNX Runtime (MIT), so it
  is the same docTR model family as in the plan but needs no PyTorch: a small install on Windows and
  fast on a normal CPU. Detection model `fast_base` finds the words; recognition model `parseq` reads
  them. Change with `OCR_DET_ARCH` / `OCR_RECO_ARCH`.
- Models download once (about 135 MB, from the OnnxTR GitHub releases) into `backend\data\ocr-models`
  (`OCR_MODEL_DIR`). `python manage.py download_ocr_models` does it in advance. After that it works offline.
- Flow: the "read text" step finds no text in a scan or photo, marks it "Scanned: needs OCR" and adds an
  OCR job. The OCR job turns each page into a picture (`OCR_RENDER_DPI`, 200 in .env.example), fixes photo
  rotation and contrast, finds and reads every word with a confidence score, then rebuilds the lines
  (taking out the page tilt, so slightly crooked scans still give straight rows like
  `CGST @9%    463.50`). Status becomes **Text ready**, method **OCR**.
- On the document page, OCR word boxes are coloured: green = sure (85%+), orange = check (50 to 85%),
  red = unsure. The average confidence is shown above the text.
- Measured on the sample invoices (synthetic, made-up companies): all 36 key values found (invoice
  numbers, dates, GSTINs, taxable value, taxes, totals) across the 5 files. Scanned pages took about
  4 to 7 seconds each on the build machine's CPU; digital PDFs take milliseconds.
- Everything stays on your PC. No paid API, no cloud OCR.

## D4: layout understanding

Our own rule-based module, `backend/apps/documents/reading/layout.py`. It works on the words and
boxes from either the PDF or OCR, so digital and scanned invoices get the same treatment. For each page
it finds:

- **Lines** in reading order, with page tilt taken out and each line split into column segments.
- **Blocks**: lines that belong together (an address, the label column, the totals, the items table).
- **Labels and values**: `Invoice No: SST-0418` (label and value in one place),
  `Invoice No:    SST-0418` (value in the next column), `Taxable Value    16,200.00` (label then amount)
  and `Bill To:` followed by the address lines under it.
- **Tables**: a header row with words like #, Description, HSN/SAC, Qty, Rate, GST %, Amount; then
  rows placed into those columns. Long descriptions that wrap are joined back into one cell, and the
  table stops at the totals.
- **Clean-up**: giant watermark letters (SAMPLE, PAID) and tiny unsure OCR marks are left out, and stray
  marks stuck to numbers are removed (`1:` becomes `1`, `2'` becomes `2`).
- Email text uses the same output from `Label: value` and `a | b | c` rows.

The layout runs right after the text is read (milliseconds). `python manage.py rebuild_layout` redoes it
for every read document after an update to the rules. On the document page, **What was found** has the
tabs Labels and values, Tables and Text. Hover a label to see where it and its value are on the page;
"Show on page" switches between words, blocks and tables. On the 4 sample invoices every label/value
pair and every table row matched the expected values (see `tests/test_layout.py`).

## D4.1: worker fixes

- When `run_worker` starts it puts back jobs left "running" by a closed or older worker on the same computer
  (and any job running longer than 15 minutes), and gives documents stuck on Reading their real status.
- A job step the worker does not know (made by a newer version) is put back for 5 minutes instead of crashing.
- `POST /documents/{id}/retry/` ("Read again") works for failed documents and for documents on Waiting/Reading
  that have not changed for 2 minutes. Old unfinished jobs for that document are cancelled. `can_retry` in the
  document JSON says when the button is shown.
- `python manage.py worker_check` checks the database, migrations, installed parts and OCR models, and shows the queue.
- `backend\start-worker.bat` runs the check, then the worker.

## D5: transaction extraction + review

- `apps/documents/extraction.py` (our own rules, no AI service): reads the layout of every page and finds
  type, number, date, due date, seller / buyer name and GSTIN, place of supply, taxable value, CGST, SGST,
  IGST, cess, round off, total, line items (description, HSN/SAC, qty, rate, GST %, amount), and for
  receipts: against invoice, payment mode and reference.
- GSTINs: common OCR mix-ups are fixed (O/0, I/1, S/5, B/8) and the check digit is tested.
  The made-up sample GSTINs fail this check, so the samples show 2 warnings each. Real GSTINs pass.
- Purchase or sales: the GSTIN found in most of your documents (at least 2) is taken as your company.
  It is the buyer on purchase invoices and the seller on sales invoices. You can change the type yourself.
- Checks shown as warnings: missing number/date/total, CGST not equal to SGST, IGST with CGST, taxable +
  taxes not equal to total, line items not adding up to the taxable value.
- Runs right after text and layout (job step `extract_fields`). Status becomes **Needs review**.
  Saving the review keeps your values even if the document is read again. **Approve** marks it as checked.
- Migration 0009 queues extraction for documents read before D5.

## D6: Excel / CSV download

- Documents page, "Download extracted data": Excel (.xlsx) with sheets **Documents** and **Line items**,
  or CSV (one row per document, or one row per line item). Filters: type, only approved.
- `GET /api/v1/documents/export/?file=xlsx|csv&table=documents|items&only_approved=true&document_type=...`
- Amounts are numbers with 2 decimals, dates are real dates (DD-MM-YYYY). Text starting with = + - @ is
  never written as a formula. CSV is UTF-8 with BOM so Excel shows ₹ correctly.

## Easier use (after D6)

- Auto-import (`auto_import.py`): Gmail search `has:attachment` + PDF/image file names + words such as
  invoice, bill, receipt, payment, GST, newer_than:N days. PDFs and pictures over 30 KB (not logos) are
  imported. Each email is remembered in `CheckedEmail`, so it is fetched once. Runs on "Find invoices
  now" and in the worker every `AUTO_IMPORT_EVERY_MINUTES` (15) for users who switched it on.
- Dashboard (`dashboard.py`): documents count in the month of their invoice date (import date if none).
- Confidence: `extraction.confidence()` stores the lowest OCR word confidence of each value in
  `Extraction.confidence`; the review form lists values below 0.85 that the user has not changed.
- `start-all.bat` opens backend, worker and website windows and the browser.

## L3: other languages and countries (English + German)

- **Rule files you can edit** in `backend/apps/documents/rules/`:
  `languages/en.json`, `languages/de.json` (label words such as "Invoice No." / "Rechnungsnummer",
  table headers, month names) and `countries/IN.json`, `DE.json`, `AT.json`, `CH.json`, `GB.json`,
  `CA.json`, `US.json`, `FR.json` (decimal mark, date order, currency, tax ID formats, address words).
  The labels of all languages are always used. A broken file stops the worker with a clear message.
  Restart the worker after editing a file.
- **Country** comes only from evidence printed on the invoice: the seller's tax ID format, currency codes
  and signs, the seller's address and tax names. **Never from the language**: an English invoice can be
  from India, the UK, Canada or Germany; a German one from Germany, Austria or Switzerland. When the
  evidence is missing or disagrees, the country stays "Not sure" (yellow) and you choose it on the review
  screen; the values are then read again with that country's rules. Your choice is kept.
- **Language** (offline, langdetect) is saved as a hint only.
- **Numbers**: 1,234.56 / 1.234,56 / 1,08,300.00 are read from the document's own amounts, then the
  country's rule. **Dates**: day first (India, UK, Germany), month first (US); in Canada both are used,
  so a date like 05/12/2026 is marked yellow. Month names in English and German.
- **Currency**: ISO code (INR, EUR, GBP, CAD, USD, CHF). A "$" becomes CAD only with Canadian evidence;
  a "$" alone is never guessed (yellow). Amounts are never converted.
- **Originals**: the printed label and value of each field are saved (`originals`), e.g.
  `{"number": {"label": "Rechnungsnummer", "value": "RE-2026-0412"}}`. Nothing is translated.
- **Yellow marks** (`uncertain`): date order, number style, currency or country not sure. Documents with
  yellow marks are not approved by "Approve selected"; nothing is ever approved automatically.
- **OCR** `OCR_ENGINE=by-language` (value in .env.example): on German pages a second model (multilingual PARSeq,
  Apache-2.0, 97 MB, pinned version, chosen in L2) adds ä ö ü ß to words; other pages are read exactly
  as before. `python manage.py download_ocr_models` downloads it once; reading never downloads. If it is
  missing, OCR works as before and the worker log says so. `OCR_ENGINE=current` switches it off.
- Documents read before L3: `python manage.py describe_documents` adds language, country, originals and
  yellow marks once, without changing values, corrections or approvals.
- Tax lines for VAT / MwSt / GST / HST / PST and tax ID checks for other countries: see L4.

## L4: tax lines, tax ID checks and possible duplicates

- **Tax lines.** Each invoice has a list `tax_lines`: `type` (code), `label` (as printed), `rate` (%),
  `base` (the amount the tax is on, if printed), `amount`, `included` (already inside the prices,
  "inkl. / enthaltene MwSt."). Examples: "zzgl. MwSt. 19 % auf 161,50 €", "VAT @ 5% on £120.00",
  "GST (5%)", "QST (9.975%)", "HST 13%", "CGST @ 9%". Several rates on one invoice are kept apart.
- **Tax types are in an editable file**: `backend/apps/documents/rules/taxes.json` (CGST, SGST, UTGST,
  IGST, Cess, VAT, GST, HST, PST, QST, Other). Add a type or a printed word there and restart the
  worker; a broken file stops with a clear message.
- **The old CGST / SGST / IGST / Cess columns keep working.** They are filled from the tax lines (and
  the other way round for documents read before L4), so Excel, the dashboard and purchase/sales
  detection are unchanged.
- **Tax ID checks** (`tax_ids.py`, plain Python, offline): GSTIN (India), USt-IdNr. (Germany), UID ATU
  (Austria), UID CHE (Switzerland), VAT (UK), Business Number (Canada), TVA (France). Each is reported
  as three separate answers: format, check digit, and official register = **not checked** (that would
  send the number to an outside service). Same rules as python-stdnum (compared on 140,000 random
  numbers; python-stdnum is not installed in the app). The review screen shows the result under each
  tax ID; a wrong one is also a warning.
- **One tax ID per party**: `seller_tax_id` / `buyer_tax_id`. When it is a GSTIN, `seller_gstin` /
  `buyer_gstin` are filled too (old columns).
- **Checks for every country**: net + taxes = total (taxes "included" in the prices are allowed for), and
  rate × base = tax amount when both are printed. The GST rules (CGST = SGST, IGST alone) stay
  India-only.
- **Possible duplicates**: the same seller (tax ID, or name when a tax ID is missing), invoice number
  (ignoring spaces, dashes, case) and total as an OLDER document of the same user, e.g. the PDF and a
  scan of one invoice. It is only flagged: a yellow box with a link to the first file, a warning, and
  "Approve selected" skips it. Nothing is deleted or merged. Fixing the number clears the flag.
- **Line items**: the row number that OCR joins to the description ("1 Visiting cards") is removed, and
  an "Item" code column is no longer taken as the description when a "Description" column exists.
- Documents read before L4: `python manage.py describe_documents` adds the tax ID checks and the
  duplicate flag once, without changing values, corrections or approvals.
- Excel / CSV: the Tax lines sheet and Country / Language / Tax ID columns were added in L6 (see below).

## L5: originals on the review screen + optional English translation

- **Originals under every value.** Under each field the review screen shows the label and value exactly
  as printed ("On the invoice: Rechnungs-Nr.: RW-26-0457"). They come from `Extraction.originals`, which
  is never changed by corrections.
- **Optional German → English translation of line-item descriptions only.** It is shown in small grey
  text under the description ("English (machine translation): Brake linings (set)"). It is never put into
  a field, never saved as a value, never exported and never used for checks. Invoice numbers, tax IDs,
  company names, dates, currencies and amounts are never sent to the translator.
- If the digits in the English text differ from the original (for example "m²" → "m2"), an amber note
  says "The numbers differ from the original. The original is what counts."
- **Engine**: Argos Translate German-English model v1.3 (MIT / CC0), run directly with CTranslate2
  (MIT) and SentencePiece (Apache-2.0). The `argostranslate` package itself is not used, because it
  would install PyTorch. Fully offline after a one-time download (about 150 MB):
  `pip install -r requirements\translation.txt` then `python manage.py download_translation_model`.
  The download is checked against `TRANSLATION_MODEL_SHA256`; only the 5 model files are unpacked.
- **Settings** (all in `backend\.env`): `TRANSLATION_ENABLED`, `TRANSLATION_MODEL_DIR`,
  `TRANSLATION_MODEL_URL`, `TRANSLATION_MODEL_SHA256`. With `TRANSLATION_ENABLED=False`, or when it is
  not installed, the app works exactly as before and the screen says why there is no translation.
- When: after reading a German document, after you save a changed description, and for old documents
  with `python manage.py describe_documents`. Stored in `Extraction.translations`
  (`{"engine", "language", "texts": {original: english}}`).
- Notes / free text are not extracted as a field yet, so only descriptions are translated.

## L6: Excel / CSV for every country

- **Documents sheet / CSV**: every old column is kept with the same title and order, so existing sheets
  and imports keep working. New columns: Country, Language, Seller / Buyer tax ID, tax ID type, tax ID
  check ("format OK; check digit OK; official register not checked"), one column per tax type from
  `rules/taxes.json` that has no Indian column (VAT, GST, HST, PST, QST, Other tax; a type you add to the
  file gets its own column), Total tax, Tax included in prices (Yes / No / Partly), Possible duplicate.
- **Tax lines sheet** (and CSV `table=taxes`): one row per tax line: number, date, seller, buyer, country,
  tax type, tax name, as printed, rate %, on amount, tax amount, included in prices, currency.
  Two VAT rates on one UK invoice, or GST + QST in Quebec, are two rows.
- **Line items sheet**: new Currency column. The English translation (L5) is not exported.
- **Amounts are never converted.** Each row has its own currency. Filter by Currency before adding up.
- Documents read before L4 get their tax lines from their CGST / SGST / IGST / Cess values.
- Cells that start like a formula are still written as plain text, on every sheet.

## Where files go

`backend\data\documents\<user id>\<random>.bin`, encrypted with `TOKEN_ENCRYPTION_KEYS`. Change the
folder with `DOCUMENT_STORAGE_DIR` in `backend\.env`. Back up this folder together with your `.env`
key: without the key the files cannot be opened.

## Security

- Gmail stays read-only (`gmail.readonly`); no new permission.
- File names from emails are never used as paths on disk.
- The real file type is checked from the bytes, not the name.
- Downloads are always sent as attachments with `nosniff` and a sandbox CSP.
- Logs record only ids and counts, never file names, subjects or contents.
- Every query is filtered by the logged-in user.

## Tests

`backend/apps/documents/tests/test_import.py` (21 tests) and `test_reading.py` (25 tests), with
synthetic files built in code; `frontend/tests/documents.test.tsx` (9 tests). Sample invoices with
their correct values (for accuracy checks in D3 to D7) are in the project files, `sample-invoices/`.

Note: page text is kept in the database (table `documents_ocrresult`) so later steps can search and
extract it; the original files stay encrypted on disk. PDF libraries' debug logs are switched off
because they print document text.
