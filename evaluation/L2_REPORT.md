# Milestone L2 report: OCR engines side by side (updated 2026-12-15)

L2 only changes the `evaluation/` folder. The app is **not** changed: the current OCR engine is
still the one the app uses, and there is no change to the database, Gmail or any app code
(checked file by file).

**Update 2026-12-15 (after your laptop run):** your laptop gave exactly the same accuracy as the
cloud for all 3 engines (every must-read count matches). Based on your numbers I added a 4th engine,
**by-language**, and fixed the combined engine (details below). by-language is now my recommendation.

## What was tested

| Engine | What it is |
|---|---|
| **current** | Today's engine: OnnxTR text finder `fast_base` + text reader `parseq` (French character set: no ä, ö, ß) |
| **multilingual** | Same text finder + the multilingual PARSeq reader `Felix92/onnxtr-parseq-multilingual-v1` (Apache-2.0, 97 MB, 195 characters incl. ä ö ü ß). Version pinned. |
| **combined** | The current engine reads every word. The multilingual reader reads each word again, and its reading is used **only** when it is the same word with ä ö ü ß added (Burobedarf → Bürobedarf, StraBe → Straße), and only when a document has at least 3 such words. Numbers, amounts, tax IDs and all other words keep today's reading. |
| **by-language** (new) | Same as combined, but the second reading is done **only when the invoice text is German** (offline language detection). English, Indian and French invoices get no extra work, so they keep today's speed. |

Fix on 2026-12-15 (combined and by-language): punctuation around a word always stays as today's
reader saw it ("Munchen," → "München," and not "München"; no stray "_"), and "neutralweis" →
"neutralweiß" is now allowed (ß read as one "s"). Foreign letters such as Š, Ñ are never added.

## Result in one table (cloud, 30 sample files, run 2026-12-15)

| | current | multilingual | combined | by-language |
|---|---|---|---|---|
| English UK / Canada / India: words read right | 97.6–99.3% | 95.7–98.3% (worse) | same as current | **same as current** |
| German: words with ä ö ü ß read right | 0% | 100% | 94–100% | **94–100%** |
| German: must-read values | 29/65 | 65/65 | 64/65 | **64/65** |
| French: accented words | 92.9% | 92.9% | 92.9% | 92.9% |
| Important fields (proposed rules from L1) | 164/183 | 168/183 | 172/183 | **172/183** |
| Tax lines / tax IDs (proposed rules) | 41/41, 37/37 | 39/41, 35/37 (worse) | 41/41, 37/37 | **41/41, 37/37** |
| Time per scanned page, all scans | 1.00× | 1.05× | 1.56× | **1.07×** |
| Time per scanned page, German only | 1.00× | about 1.05× | about 1.5× | **1.4×** |
| Time per scanned page, other languages | 1.00× | about 1.05× | about 1.6× | **1.0× (no change)** |
| Peak RAM (cloud) | 1.91 GB | 1.92 GB | 2.50 GB | 2.46 GB |

The 1 German must-read still missed is "neutralweiß" on one held-out scan.

Full tables: `reports/L2-comparison.md`. Each engine's details: `reports/l2-<engine>.md`.

## Your laptop (2026-12-15, 3 engines)

| | current | multilingual | combined |
|---|---|---|---|
| Must-read, all files | same as cloud | same as cloud | same as cloud |
| Scan / photo, seconds per page | 5.6–8.3 s | 6.3–9.2 s | 8.6–13.2 s |

Why the must-read counts look good for "multilingual": must-read only checks a few key words. Its
problems are in other words and IDs ("Sampie", "Subtotai", "RTO001"), which the full report counts.

**Estimate for by-language on your laptop:** English, Indian and French scans stay at about 6–8 s;
German scans about 10–11 s (today 5.6–8.3 s). Please run the benchmark again to get real numbers.

## Pass rule (from the plan)

*"At least as accurate as today's engine on English and Indian samples, clearly better on German
and French, and not much slower on your laptop."*

- **multilingual alone: does not pass** (fails 9 of 25 checks): new mistakes in English and in IDs.
- **combined: passes 24 of 25**, but every scanned page is about 1.6× slower.
- **by-language: passes 24 of 25**, same accuracy as combined, and only German pages are slower.
- The 1 failed check for both is French: it is **unchanged** (92.9%), not "clearly better". Today's
  engine already reads French accents; the only French miss is "œ" (in "main-d'œuvre"), which
  neither model can read.
- Digital PDFs are not affected (no OCR).

## Language detection (a hint only, never used to decide the country)

| Detector | Size | Whole invoices | Short texts (headers, footers) |
|---|---|---|---|
| langdetect (already installed with OnnxTR) | 0 MB extra | 30/30 | 10/11 (one English header read as French) |
| Lingua | about 290 MB extra | 30/30 | 11/11 |

by-language uses langdetect on the whole page text (30/30 right). It only decides whether to read
the page a second time. It is **never** used to decide the country. Saving the language per
document needs a database change, so it is **not** done in L2.

## Things to know

- The multilingual reader has no "₹" sign. In combined and by-language this does not matter,
  because amounts and symbols always keep today's reading.
- If a German invoice were detected as another language, it would simply be read like today
  (no ä ö ü ß), never worse than today.
- Like L1, these are samples I made. The 2 held-out invoices help, but real invoices would give a
  truer score.
- The benchmark is `python evaluation\ocr_benchmark.py` (not a `manage.py` command), so that no app
  file changes in L2.

## Decisions for you

1. **Engine:** I recommend **by-language** for the next step (added to the app later as an optional
   setting, with today's engine still the default until you switch).
2. **Speed limit:** is about 10–11 s per German scanned page OK on your laptop (other scans unchanged)?
3. **French:** is "not worse" OK for French, since French is only used for the OCR test?

---

## The 6 required points

1. **Files changed** (all in `evaluation/`): new `ocr_engines.py` (the 4 engines), `ocr_benchmark.py`
   (side-by-side command), `language_detect.py`, `L2_REPORT.md`; `evaluate.py` gets `--ocr`,
   mean confidence (shown only), accent changes per file and language detection; tests and README
   updated; new reports `reports/L2-comparison.md` and `reports/l2-*.md`.
2. **Dependencies added:** none to the app and no new Python package. One model download:
   multilingual PARSeq, 97 MB, Apache-2.0, from huggingface.co, once, into
   `backend\data\ocr-models\hub` (you already have it). It uses `huggingface_hub`, which OnnxTR
   already installed. Lingua (290 MB) was only tested in the cloud and is not needed.
3. **Database migrations:** none.
4. **Automated tests:** evaluation 157 passed in the cloud (156 + 1 skipped on a PC without
   python-stdnum); existing backend 200 passed; existing frontend 53 passed.
5. **Accuracy report:** above and `reports/L2-comparison.md`.
6. **Windows PowerShell steps:** below.

## Windows PowerShell steps

1. Unzip `Mail2Ledger-AI-L2.1.zip`. Delete your old `evaluation` folder and copy in the new one.
   (The model is already downloaded, so no internet is needed this time.)
2. Run:

```powershell
cd D:\ANURAG\PROJECT\Mail2Ledger-AI
.\backend\.venv\Scripts\Activate.ps1
python -m pytest evaluation\tests -q -p no:django --noconftest
python evaluation\ocr_benchmark.py
```

3. The tests should show "156 passed, 1 skipped". The benchmark runs the 4 engines one after the
   other (about 12 minutes).
4. Send me the file `evaluation\reports\L2-comparison.md` (or paste its section "3. Speed and memory").
