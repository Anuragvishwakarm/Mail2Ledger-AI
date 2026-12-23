# L2: OCR engines side by side

Machine: Linux 6.18.44-fc-v1782 (x86_64, 4 CPUs), Python 3.13.18.

- **current**: OnnxTR fast_base + parseq
- **multilingual**: OnnxTR fast_base + Felix92/onnxtr-parseq-multilingual-v1@7d73299
- **combined**: OnnxTR fast_base + Felix92/onnxtr-parseq-multilingual-v1@7d73299
- **by-language**: OnnxTR fast_base + Felix92/onnxtr-parseq-multilingual-v1@7d73299

Nothing in the app was changed. Each engine ran in its own process on the same samples.
OCR confidence is shown for information only; it is never used as an accuracy score.

## 1. OCR accuracy per language (scans and photos vs. the real text)

| Group | Score | current | multilingual | combined | by-language |
|---|---|---|---|---|---|
| Canada | Characters | 98.2% | 98.4% | 98.2% | 98.2% |
| Canada | Words | 99.3% | 98.3% | 99.3% | 99.3% |
| Canada | Must-read values | 22/22 | 22/22 | 22/22 | 22/22 |
| Canada | Mean confidence (info) | 99.8% | 99.8% | 99.8% | 99.8% |
| Germany held-out | Characters | 90.7% | 92.5% | 91.9% | 91.9% |
| Germany held-out | Words | 88.1% | 97.7% | 96.6% | 96.6% |
| Germany held-out | Accented words | 0.0% | 100.0% | 93.8% | 93.8% |
| Germany held-out | Must-read values | 8/20 | 20/20 | 19/20 | 19/20 |
| Germany held-out | Mean confidence (info) | 98.8% | 99.5% | 98.8% | 98.8% |
| Germany | Characters | 93.8% | 94.4% | 95.2% | 95.2% |
| Germany | Words | 86.4% | 92.6% | 96.4% | 96.4% |
| Germany | Accented words | 0.0% | 100.0% | 100.0% | 100.0% |
| Germany | Must-read values | 21/45 | 45/45 | 45/45 | 45/45 |
| Germany | Mean confidence (info) | 99.7% | 99.6% | 99.7% | 99.7% |
| France | Characters | 98.1% | 97.9% | 98.1% | 98.1% |
| France | Words | 96.7% | 95.2% | 96.7% | 96.7% |
| France | Accented words | 92.9% | 92.9% | 92.9% | 92.9% |
| France | Must-read values | 20/22 | 20/22 | 20/22 | 20/22 |
| France | Mean confidence (info) | 99.6% | 98.7% | 99.6% | 99.6% |
| India | Characters | 98.7% | 98.5% | 98.7% | 98.7% |
| India | Words | 99.1% | 98.2% | 99.1% | 99.1% |
| India | Must-read values | 6/6 | 6/6 | 6/6 | 6/6 |
| India | Mean confidence (info) | 99.5% | 99.4% | 99.5% | 99.5% |
| UK held-out | Characters | 98.2% | 98.4% | 98.2% | 98.2% |
| UK held-out | Words | 97.6% | 97.6% | 97.6% | 97.6% |
| UK held-out | Must-read values | 15/15 | 15/15 | 15/15 | 15/15 |
| UK held-out | Mean confidence (info) | 99.5% | 99.7% | 99.5% | 99.5% |
| UK | Characters | 98.8% | 98.4% | 98.8% | 98.8% |
| UK | Words | 98.7% | 95.7% | 98.7% | 98.7% |
| UK | Must-read values | 21/21 | 21/21 | 21/21 | 21/21 |
| UK | Mean confidence (info) | 99.8% | 99.6% | 99.8% | 99.8% |

## 2. Extraction with each engine (all 30 files)

**Today's app rules**

| Score | current | multilingual | combined | by-language |
|---|---|---|---|---|
| Important fields | 116/183 (63%) | 111/183 (61%) | 116/183 (63%) | 116/183 (63%) |
| Currency | 13/27 (48%) | 13/27 (48%) | 13/27 (48%) | 13/27 (48%) |
| Tax lines | 9/41 (22%) | 9/41 (22%) | 9/41 (22%) | 9/41 (22%) |
| Tax IDs | 12/37 (32%) | 12/37 (32%) | 12/37 (32%) | 12/37 (32%) |
| Line items | 19/26 (73%) | 16/26 (62%) | 19/26 (73%) | 19/26 (73%) |
| Failures caused by OCR | 0 | 8 | 0 | 0 |

**Proposed rules from L1**

| Score | current | multilingual | combined | by-language |
|---|---|---|---|---|
| Important fields | 164/183 (90%) | 168/183 (92%) | 172/183 (94%) | 172/183 (94%) |
| Currency | 27/27 (100%) | 27/27 (100%) | 27/27 (100%) | 27/27 (100%) |
| Tax lines | 41/41 (100%) | 39/41 (95%) | 41/41 (100%) | 41/41 (100%) |
| Tax IDs | 37/37 (100%) | 35/37 (95%) | 37/37 (100%) | 37/37 (100%) |
| Line items | 23/26 (88%) | 23/26 (88%) | 23/26 (88%) | 23/26 (88%) |
| Failures caused by OCR | 8 | 8 | 0 | 0 |

## 3. Speed and memory

| | current | multilingual | combined | by-language |
|---|---|---|---|---|
| Model loading (once) | 1.8 s | 1.6 s | 2.5 s | 2.4 s |
| Scan / photo, s per page | 3.1837 (1.00×) | 3.35 (1.05×) | 4.9816 (1.56×) | 3.4089 (1.07×) |
| Slowest page | 4.58 s | 4.3 s | 6.48 s | 5.64 s |
| Peak RAM | 1905.2 MB (1.00×) | 1919.0 MB (1.01×) | 2498.2 MB (1.31×) | 2456.1 MB (1.29×) |

## 4. Pass rule (from the plan)

The new engine must be at least as accurate as today's on English and Indian samples, clearly better
on German and French, and not much slower on your laptop (the speed limit is agreed after these numbers).

### multilingual: fails 9 of 25 accuracy checks

| Check | Result | current → multilingual |
|---|---|---|
| UK: char accuracy not lower | **FAIL** | 98.8% → 98.4% |
| UK: word accuracy not lower | **FAIL** | 98.7% → 95.7% |
| UK: must-read values not lower | pass | [21, 21] → [21, 21] |
| UK held-out: char accuracy not lower | pass | 98.2% → 98.4% |
| UK held-out: word accuracy not lower | pass | 97.6% → 97.6% |
| UK held-out: must-read values not lower | pass | [15, 15] → [15, 15] |
| Canada: char accuracy not lower | pass | 98.2% → 98.4% |
| Canada: word accuracy not lower | **FAIL** | 99.3% → 98.3% |
| Canada: must-read values not lower | pass | [22, 22] → [22, 22] |
| India: char accuracy not lower | pass | 98.7% → 98.5% |
| India: word accuracy not lower | **FAIL** | 99.1% → 98.2% |
| India: must-read values not lower | pass | [6, 6] → [6, 6] |
| Germany: accented words clearly better (+5 points or more) | pass | 0.0% → 100.0% |
| Germany held-out: accented words clearly better (+5 points or more) | pass | 0.0% → 100.0% |
| France: accented words clearly better (+5 points or more) | **FAIL** | 92.9% → 92.9% |
| Extraction (app rules): key fields not lower | **FAIL** | 116/183 (63%) → 111/183 (61%) |
| Extraction (app rules): currency not lower | pass | 13/27 (48%) → 13/27 (48%) |
| Extraction (app rules): tax lines not lower | pass | 9/41 (22%) → 9/41 (22%) |
| Extraction (app rules): tax ids not lower | pass | 12/37 (32%) → 12/37 (32%) |
| Extraction (app rules): line items not lower | **FAIL** | 19/26 (73%) → 16/26 (62%) |
| Extraction (proposed rules): key fields not lower | pass | 164/183 (90%) → 168/183 (92%) |
| Extraction (proposed rules): currency not lower | pass | 27/27 (100%) → 27/27 (100%) |
| Extraction (proposed rules): tax lines not lower | **FAIL** | 41/41 (100%) → 39/41 (95%) |
| Extraction (proposed rules): tax ids not lower | **FAIL** | 37/37 (100%) → 35/37 (95%) |
| Extraction (proposed rules): line items not lower | pass | 23/26 (88%) → 23/26 (88%) |

Speed: 1.05× the current engine's time per scanned page; RAM 1.01×. You decide if this is acceptable.

### combined: fails 1 of 25 accuracy checks

| Check | Result | current → combined |
|---|---|---|
| UK: char accuracy not lower | pass | 98.8% → 98.8% |
| UK: word accuracy not lower | pass | 98.7% → 98.7% |
| UK: must-read values not lower | pass | [21, 21] → [21, 21] |
| UK held-out: char accuracy not lower | pass | 98.2% → 98.2% |
| UK held-out: word accuracy not lower | pass | 97.6% → 97.6% |
| UK held-out: must-read values not lower | pass | [15, 15] → [15, 15] |
| Canada: char accuracy not lower | pass | 98.2% → 98.2% |
| Canada: word accuracy not lower | pass | 99.3% → 99.3% |
| Canada: must-read values not lower | pass | [22, 22] → [22, 22] |
| India: char accuracy not lower | pass | 98.7% → 98.7% |
| India: word accuracy not lower | pass | 99.1% → 99.1% |
| India: must-read values not lower | pass | [6, 6] → [6, 6] |
| Germany: accented words clearly better (+5 points or more) | pass | 0.0% → 100.0% |
| Germany held-out: accented words clearly better (+5 points or more) | pass | 0.0% → 93.8% |
| France: accented words clearly better (+5 points or more) | **FAIL** | 92.9% → 92.9% |
| Extraction (app rules): key fields not lower | pass | 116/183 (63%) → 116/183 (63%) |
| Extraction (app rules): currency not lower | pass | 13/27 (48%) → 13/27 (48%) |
| Extraction (app rules): tax lines not lower | pass | 9/41 (22%) → 9/41 (22%) |
| Extraction (app rules): tax ids not lower | pass | 12/37 (32%) → 12/37 (32%) |
| Extraction (app rules): line items not lower | pass | 19/26 (73%) → 19/26 (73%) |
| Extraction (proposed rules): key fields not lower | pass | 164/183 (90%) → 172/183 (94%) |
| Extraction (proposed rules): currency not lower | pass | 27/27 (100%) → 27/27 (100%) |
| Extraction (proposed rules): tax lines not lower | pass | 41/41 (100%) → 41/41 (100%) |
| Extraction (proposed rules): tax ids not lower | pass | 37/37 (100%) → 37/37 (100%) |
| Extraction (proposed rules): line items not lower | pass | 23/26 (88%) → 23/26 (88%) |

Speed: 1.56× the current engine's time per scanned page; RAM 1.31×. You decide if this is acceptable.

### by-language: fails 1 of 25 accuracy checks

| Check | Result | current → by-language |
|---|---|---|
| UK: char accuracy not lower | pass | 98.8% → 98.8% |
| UK: word accuracy not lower | pass | 98.7% → 98.7% |
| UK: must-read values not lower | pass | [21, 21] → [21, 21] |
| UK held-out: char accuracy not lower | pass | 98.2% → 98.2% |
| UK held-out: word accuracy not lower | pass | 97.6% → 97.6% |
| UK held-out: must-read values not lower | pass | [15, 15] → [15, 15] |
| Canada: char accuracy not lower | pass | 98.2% → 98.2% |
| Canada: word accuracy not lower | pass | 99.3% → 99.3% |
| Canada: must-read values not lower | pass | [22, 22] → [22, 22] |
| India: char accuracy not lower | pass | 98.7% → 98.7% |
| India: word accuracy not lower | pass | 99.1% → 99.1% |
| India: must-read values not lower | pass | [6, 6] → [6, 6] |
| Germany: accented words clearly better (+5 points or more) | pass | 0.0% → 100.0% |
| Germany held-out: accented words clearly better (+5 points or more) | pass | 0.0% → 93.8% |
| France: accented words clearly better (+5 points or more) | **FAIL** | 92.9% → 92.9% |
| Extraction (app rules): key fields not lower | pass | 116/183 (63%) → 116/183 (63%) |
| Extraction (app rules): currency not lower | pass | 13/27 (48%) → 13/27 (48%) |
| Extraction (app rules): tax lines not lower | pass | 9/41 (22%) → 9/41 (22%) |
| Extraction (app rules): tax ids not lower | pass | 12/37 (32%) → 12/37 (32%) |
| Extraction (app rules): line items not lower | pass | 19/26 (73%) → 19/26 (73%) |
| Extraction (proposed rules): key fields not lower | pass | 164/183 (90%) → 172/183 (94%) |
| Extraction (proposed rules): currency not lower | pass | 27/27 (100%) → 27/27 (100%) |
| Extraction (proposed rules): tax lines not lower | pass | 41/41 (100%) → 41/41 (100%) |
| Extraction (proposed rules): tax ids not lower | pass | 37/37 (100%) → 37/37 (100%) |
| Extraction (proposed rules): line items not lower | pass | 23/26 (88%) → 23/26 (88%) |

Speed: 1.07× the current engine's time per scanned page; RAM 1.29×. You decide if this is acceptable.

## 5. Language detection (a hint only, never used to decide the country)

| Detector | Whole sample invoices | Short invoice texts (headers, footers) |
|---|---|---|
| langdetect | 30/30 (100%) | 10/11, wrong: [('en', 'fr')] |
| lingua | 30/30 (100%) | 11/11 |
