# Milestone L1 report (corrected, 2026-12-10)

L1 still only changes the `evaluation/` folder. The app was **not** changed: no change to the
OCR pipeline, database, Gmail connection or any app code. Every file outside `evaluation/`
is the same as in the last version you have (checked file by file).

**Before** = today's app extraction rules. **After** = proposed rules, written and tested
only inside `evaluation/proposed_rules.py`. Both use the same text from the same OCR / PDF
reading, so the difference shows what the rules fix and what they cannot fix.

---

## A. Why the extraction failed (root causes)

| # | Problem seen | Root cause (app file) | Caused by | Fix tested in L1? |
|---|---|---|---|---|
| 1 | German number, dates, total not found even on the digital PDF (2/12) | The label list knows only English / Indian labels: no Rechnungsnummer, Rechnungsdatum, Fälligkeitsdatum, Nettobetrag, Gesamtbetrag (`extraction.py` LABEL_RULES) | Rules | Yes: labels in several languages |
| 2 | German labels become garbled, e.g. "Fälligkeitsdatum" → "flligkeitsdatum" | Label cleaning removes every non-English letter (`reading/layout.py` norm_label) | Rules | Yes (proposed rules read the original line text) |
| 3 | **German amounts read 100× too big**: "234,88 €" → 23488 | Comma is always treated as a thousands separator (`extraction.py` parse_amount) | Rules | Yes: decimal comma or point decided per document from its own amounts |
| 4 | German table not found, items read as labels | Table header words are English only: Pos, Beschreibung, Menge, Einzelpreis, Betrag are unknown (`layout.py`) | Rules | Yes (header words in several languages) |
| 5 | UK / Canada total missing | "Total (GBP)", "Total (CAD)" not accepted; only "Total", "Total INR/Rs" (`extraction.py`) | Rules | Yes |
| 6 | VAT, MwSt, GST, PST, HST lines missing | Only CGST / SGST / IGST / cess are known, and the data has fixed CGST/SGST/IGST columns, not a list of tax lines | Rules (+ data model) | Yes, as a list of tax lines with type, rate, base, amount and original text. The app's database needs a change for this later (needs your approval). |
| 7 | GBP shown as INR | Anything that is not "$" or "€" becomes INR (`extraction.py` _type_and_currency) | Rules | Yes: ISO code first, then £ € ₹, never a default |
| 8 | CAD shown as USD | Every "$" becomes USD | Rules | Yes: "$" is decided by the country (tax ID / address / "CAD"); if unknown, it stays empty with a warning |
| 9 | UK / Canada / German tax IDs missing | Only the GSTIN pattern is searched | Rules | Yes: GSTIN, USt-IdNr, UK VAT, Canada BN, French TVA, each with its own format + checksum |
| 10 | Seller name "… (SAMPLE) RECHNUNG" / "… VAT" | Title words are English only and "VAT INVOICE" is not one | Rules | Yes |
| 11 | **ä ö ü ß lost in scans** ("Bürobedarf" → "Burobedarf", "Straße" → "StraBe") | The current OCR text model (PARSeq, "french" character set, 126 characters) has **no ä, ö, Ä, Ö or ß at all**. It has ü, but it was trained mainly on French, so it reads "u" | **OCR** | **No. This cannot be fixed by rules.** It needs a model that knows these letters: this is exactly the L2 test (multilingual model, side by side) |

Country is never taken from the language alone in the proposed rules: it comes from the tax
ID, the currency code or the address, and any conflict is shown as a warning.

## B. Indian GSTIN test data

The 4 made-up GSTINs had a wrong check character. I checked the calculation (Luhn mod 36)
against the open-source python-stdnum library on 30,000 random numbers: same result every time.
The Indian samples were re-made with corrected test values (only the last character changed):

| Old (wrong check character) | New (valid test value) | Format | Checksum | Official registration |
|---|---|---|---|---|
| 27AAKFS9876Q1Z2 | 27AAKFS9876Q1Z**T** | OK | OK | not checked |
| 27AABCD1234E1Z5 | 27AABCD1234E1Z**8** | OK | OK | not checked |
| 29AAQFB4321K1Z8 | 29AAQFB4321K1Z**6** | OK | OK | not checked |
| 27AAGFG5555P1Z9 | 27AAGFG5555P1Z**R** | OK | OK | not checked |

They are still made up and not registered. "Official registration" is never checked offline
(see `TAX_ID_VALIDATION.md`). The app's own test files were not touched.

## C. Accuracy, each score separately (cloud, 30 files)

### OCR (scans and photos compared with the real text of the digital PDF)

OCR confidence is **not** used as an accuracy score.

| Country | Character accuracy | Word accuracy | Accented words | Must-read values |
|---|---|---|---|---|
| India | 98.7% | 99.1% | - | 6/6 |
| UK | 98.8% | 98.7% | - | 21/21 |
| UK held-out | 98.2% | 97.6% | - | 15/15 |
| Canada | 98.2% | 99.3% | - | 22/22 |
| Germany | 93.8% | 86.4% | **0%** | 21/45 |
| Germany held-out | 90.7% | 88.1% | **0%** | 8/20 |
| France (OCR only) | 98.1% | 96.7% | 92.9% | 20/22 |

### Extraction, Before → After

| Score | Before (app rules) | After (proposed rules) |
|---|---|---|
| Important fields (number, dates, seller, buyer, subtotal, total) | 116/183 (63%) | 164/183 (90%) |
| Currency | 13/27 (48%) | 27/27 (100%) |
| Tax lines (type + rate + amount) | 9/41 (22%) | 41/41 (100%) |
| Tax IDs read correctly | 12/37 (32%) | 37/37 (100%) |
| Tax IDs in the answer key passing format + checksum | 6/10 on 9 Dec (the 4 Indian GSTINs failed) | 12/12 |
| Line item count | 19/26 (73%) | 23/26 (88%) |
| Failures caused by extraction rules | 145 | 14 |
| Failures caused by OCR | 0 | 8 |

Before, every failure was a rules failure: the rules failed even on the digital PDFs, which
hid the OCR problems. After fixing the rules, the 8 OCR failures become visible: all 8 are
German names with ä / ö / ü read wrongly (issue 11).

### Split: first samples vs. held-out samples

The proposed rules were written while looking at the first samples, so their score there is
optimistic. I then made **2 held-out invoices** (a German and a UK invoice with different
labels and layout) and did **not** change the rules after seeing their results:

| | Important fields | Currency | Tax lines | Tax IDs | Line items |
|---|---|---|---|---|---|
| First samples, digital PDF | 41/52 → **52/52** | 5/8 → 8/8 | 5/12 → 12/12 | 8/13 → 13/13 | 6/7 → 7/7 |
| First samples, scan/photo | 51/82 → 76/82 | 5/12 → 12/12 | 4/22 → 22/22 | 4/17 → 17/17 | 9/12 → 12/12 |
| Held-out, digital PDF | 6/14 → 11/14 | 1/2 → 2/2 | 0/2 → 2/2 | 0/2 → 2/2 | 1/2 → 1/2 |
| Held-out, scan/photo | 18/35 → 25/35 | 2/5 → 5/5 | 0/5 → 5/5 | 0/5 → 5/5 | 3/5 → 3/5 |

The held-out invoices found 4 gaps that are still rules problems:
"Zahlungsziel" (due date) and "Date of issue" are unknown labels, "Net total" is not read as the
subtotal, and the German table header (Bezeichnung, Anzahl, Preis, Gesamt) is not recognised.
**So German is not ready yet.** It needs (1) a model that reads ä ö ü ß (L2) and (2) more
real German invoices to widen the labels. Please send a few real invoices (names can be
blacked out) if you can. They give a much more honest score than samples I make myself.

### Speed and memory (cloud, 4 CPUs)

- OCR models load once: 1.7 s
- Digital PDF: 0.03 s per page
- Scan / photo: 3.0 s per page on average, slowest 4.2 s
- Peak RAM: 1.83 GB
- The proposed rules add almost no time (under 0.01 s per file)

Full details per file, with the cause of every failure: `reports/after-L1-rework.md`.
The first L1 report is kept in `reports/before/`.

---

## The 6 required points

1. **Files changed** (all in `evaluation/`): new `proposed_rules.py`; reworked `evaluate.py`;
   new `samples/_generate_india.py`; updated `samples/_generate.py` and `answer_key.json`;
   Indian samples re-made with valid GSTINs (+ `sample-scanned-invoice-digital.pdf`, the digital
   twin of the Indian scan); 7 new held-out files (`de/de-rechnung-2*`, `uk/uk-invoice-2*`);
   updated tests, README, this report; new report `reports/after-L1-rework.md`.
2. **Dependencies added:** none to the app. `evaluate.py` and the tests use only what the app
   already has. reportlab / python-stdnum are only needed to re-make the samples (optional).
3. **Database migrations:** none.
4. **Automated tests:** evaluation 137 passed (136 + 1 skipped on a PC without python-stdnum);
   existing backend 200 passed; existing frontend 53 passed.
5. **Accuracy report:** section C above and `reports/after-L1-rework.md`.
6. **Windows PowerShell steps:** below.

## Windows PowerShell steps

1. Unzip `Mail2Ledger-AI-L1-rework.zip`. Delete your old `evaluation` folder, then copy the
   new `evaluation` folder into `D:\ANURAG\PROJECT\Mail2Ledger-AI\`.
2. Run:

```powershell
cd D:\ANURAG\PROJECT\Mail2Ledger-AI
.\backend\.venv\Scripts\Activate.ps1
python -m pytest evaluation\tests -q -p no:django
python evaluation\evaluate.py --label my-laptop
```

3. The tests should show "136 passed, 1 skipped".
4. Open `evaluation\reports\my-laptop.md`. Please send me section 1 and section 6 (speed and RAM).
