# Evaluation (milestones L1 and L2)

This folder tests how well Mail2Ledger reads invoices. It does **not** change the app,
the database, the OCR setup or the Gmail connection. Nothing here is saved in the app.

| File | What it is |
|---|---|
| `samples/` | Made-up invoices (all marked SAMPLE): Germany, UK, Canada (BC and Ontario), France (OCR test only) and the existing India samples. Each has a digital PDF and scan / photo versions. |
| `samples/answer_key.json` | The correct answers for every sample: original labels, printed values, ISO values, tax lines, line items, tax IDs, and words the OCR must read. |
| `samples/_generate.py`, `samples/_generate_india.py` | Make the samples again (needs `requirements-tools.txt`). You do not need to run them. |
| `evaluate.py` | Reads every sample with the current app code, extracts with today's rules (before) and the proposed rules (after), and compares both with the answer key. |
| `proposed_rules.py` | Proposed extraction rules for German / UK / Canadian invoices. An experiment: NOT used by the app. |
| `L1_REPORT.md` | The L1 report: root causes, before / after, the 6 required points. |
| `taxid_checks.py` | Tax ID format and checksum rules (reference code, not used by the app yet). |
| `TAX_ID_VALIDATION.md` | The exact tax ID rules for India, Germany, UK, Canada (and France). |
| `ocr_engines.py` | L2: the 4 OCR engines to compare (current, multilingual, combined, by-language). Used only by the evaluation, never by the app. |
| `ocr_benchmark.py` | L2: runs all 4 engines on all samples and writes `reports/L2-comparison.md` with the pass / fail checks. |
| `language_detect.py` | L2: offline language detection test (langdetect, already installed). |
| `L2_REPORT.md` | The L2 report: engines side by side, pass rule, speed, RAM, the 6 required points. |
| `reports/` | Results. `after-L1-rework.md` is the latest; `before/` holds the first L1 report. |
| `tests/` | Checks for the answer key, the tax ID rules and the score functions. |

## Run it on Windows (PowerShell)

Copy the `evaluation` folder into `D:\ANURAG\PROJECT\Mail2Ledger-AI\` first. Then:

```powershell
cd D:\ANURAG\PROJECT\Mail2Ledger-AI
.\backend\.venv\Scripts\Activate.ps1

# 1. Tests (a few seconds). Expect: 156 passed, 1 skipped
python -m pytest evaluation\tests -q -p no:django --noconftest

# 2. Accuracy report with your laptop (about 1-2 minutes)
python evaluation\evaluate.py --label my-laptop

# 3. L2: compare the 4 OCR engines (about 12 minutes; first run downloads a 97 MB model once)
python evaluation\ocr_benchmark.py
```

Open `evaluation\reports\my-laptop.md` to see the result. It shows each score separately
(OCR characters, words, important fields, currency, tax, tax IDs), the cause of every failure
(OCR or rules), and the time per page and RAM on your laptop. No new packages are needed: it uses what the app already has.
The OCR models must already be downloaded (they are, if scanned invoices work in the app).

Useful options:

```powershell
python evaluation\evaluate.py --only de uk     # only some countries
python evaluation\evaluate.py --reco-arch parseq --label test-parseq   # pick the OCR text model
python evaluation\evaluate.py --ocr combined --label test-combined   # one OCR engine only
```
