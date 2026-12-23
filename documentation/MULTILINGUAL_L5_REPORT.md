# L5 report: originals on the review screen + optional English translation

Built and tested in the cloud on 15 Dec 2026. Nothing is approved automatically. Nothing is sent outside
your PC (the translation model is downloaded once, then runs offline). The Gmail connection is not
touched. All new settings come from `backend\.env`.

## What you get

1. **"On the invoice" under each value.** Example under Number: `On the invoice: Rechnungs-Nr.: RW-26-0457`.
   This is the original label and value as printed. It never changes, even after you correct the field.
2. **English line under German item descriptions (optional).** Example:
   `Bremsbeläge (Satz)` with `English (machine translation): Brake linings (set)` in small grey text.
   - The German text stays the value. The English text is never saved into a field, never exported and
     never used in checks.
   - Only item descriptions are translated. Invoice numbers, tax IDs, company names, dates, currency
     codes and amounts are never sent to the translator.
   - If the digits in the English text are not the same as in the original, an amber note says
     "The numbers differ from the original. The original is what counts."
3. **It is optional.** Without the install, or with `TRANSLATION_ENABLED=False`, the app works exactly as
   in L4 and the screen says why there is no English line.

## 1. Files changed

**New (backend)**
| File | What it does |
|---|---|
| `requirements/translation.txt` | Optional install: ctranslate2 + sentencepiece |
| `apps/documents/translation.py` | Loads the offline German-English model, translates a list of descriptions, checks that the digits did not change |
| `apps/documents/management/commands/download_translation_model.py` | One-time download. Checks the SHA-256, unpacks only the 5 model files, nothing else |
| `apps/documents/migrations/0013_translations.py` | Adds one field (`translations`) |
| `apps/documents/tests/test_translation_l5.py` | 9 new tests |

**Changed (backend)**: `config/settings/base.py` (4 new settings, no defaults), `.env.example`,
`models.py`, `jobs.py` (translate after reading, and in `describe_documents`), `services.py` (translate a
changed description after Save), `serializers.py` (`translation` in the extraction answer).

**Changed (frontend)**: `components/documents/review-panel.tsx` ("On the invoice" line, English line,
"No English translation" note), `types/api.ts`, `tests/documents.test.tsx` (3 new tests).

**Evaluation**: report `evaluation/reports/l5-after.md` (accuracy re-run; nothing else changed).

**Docs**: `README.md` (optional install), `DOCUMENT_PIPELINE.md`, `API_DOCUMENTATION.md`,
`DATABASE_SCHEMA.md`, this report.

## 2. Dependencies added (optional only)

| Package | Licence | Size (Windows, Python 3.13) | Why |
|---|---|---|---|
| ctranslate2 4.x | MIT | about 23 MB | Runs the translation model on the CPU |
| sentencepiece 0.2.x | Apache-2.0 | about 2 MB | Splits text into word pieces for the model |
| Model: Argos Translate German-English v1.3 | MIT / CC0 (Argos index) | 150 MB download, 157 MB on disk | The translation model |

- pip-audit: no known vulnerabilities in either package.
- The `argostranslate` package is **not** used: it would also install PyTorch, Stanza and spaCy
  (more than 1 GB). The same Argos model runs directly with ctranslate2 + sentencepiece. Its sentence
  splitter file (a PyTorch pickle) is never unpacked or loaded.
- Not in `requirements\dev.txt`: the app and all tests run without it.

## 3. Database migrations

`documents.0013_translations`: adds `translations` (empty for old rows). No data is changed or
deleted. `python manage.py describe_documents` adds English lines to old German documents (only when
translation is installed); values, corrections and approvals are not changed.

## 4. Automated tests (cloud)

- Backend: 289 passed (280 + 9 new), ruff clean, no missing migrations. One test uses the real model
  (skipped when it is not installed).
- Frontend: 62 passed (59 + 3 new), typecheck + lint clean.
- Evaluation: 211 passed.
- Real app in a browser (cloud): German and Austrian invoices show "On the invoice" lines and the English
  lines; the Austrian wrong-check-digit warning is still there; corrections save the German text.

## 5. Accuracy

**Extraction is unchanged** (48 sample files, by-language OCR): the L5 result file is identical to L4
except for timings. Important fields 300/300, currency 45/45, country 45/45, tax lines 65/65, tax IDs
58/58, line items 44/44, India 100%.

**Translation check** (8 German / Austrian sample descriptions, cloud, 4 CPUs):

| German (kept as value) | English (shown only) | Digits same? |
|---|---|---|
| Bremsbeläge (Satz) | Brake linings (set) | yes |
| Fahrradschlauch 28 Zoll | Bicycle tube 28 inches | yes |
| Montage | Assembly | yes |
| Wartung Kaffeemaschine | Maintenance coffee machine | yes |
| Entkalkungstabletten (Packung) | Decalcification tablets (package) | yes |
| Kugelschreiber blau (50 Stück) | Ballpoint pen blue (50 pieces) | yes |
| Fachbuch: Buchführung für Einsteiger | Technical book: Bookkeeping for beginners | yes |
| Druckerpapier A4, 80 g/m² (Karton, 5 x 500 Blatt) | Printer paper A4, 80 g/m2 (cardboard, 5 x 500 sheets) | no: "m²" became "m2", so the amber note shows |

- Speed: about 0.5 s for these 8 descriptions after the model is loaded (once per worker start).
- Extra memory in the worker: about 300 MB while the model is loaded.

**Please note (honest limits)**
- Machine translation can be wrong or clumsy ("Decalcification tablets" instead of "descaling tablets").
  That is why it is only a helper line and never a value.
- Only German → English. English invoices get nothing. French and other languages are not included.
- Notes and free text are not extracted as a field yet, so only line-item descriptions are translated.
- Excel / CSV are unchanged; new columns and the Tax lines sheet are L6. Translations will not go into
  Excel unless you ask for it.

## 6. Windows PowerShell steps

See the message with this report.
