# Accuracy report: l4-before

Run 2026-12-15 09:12 on Linux 6.18.44-fc-v1782 (x86_64, 4 CPUs), Python 3.13.18.
OCR engine: OnnxTR fast_base + Felix92/onnxtr-parseq-multilingual-v1@7d73299. App extraction rules version: 2.

- **App** = the app's own extraction rules in this version (since L3: language files and country rules).
- **L1 proposed** = the L1 experiment in `evaluation/proposed_rules.py` (tested here only, not in the app).
- Both use exactly the same text from the same OCR / PDF reading.
- **Held-out** invoices were made after the proposed rules were written, with other wording and
  layout, to check that the rules were not just fitted to the first samples.

## 1. Overall

| Score | App | L1 proposed |
|---|---|---|
| Important fields (number, dates, seller, buyer, subtotal, total) | 300/300 (100%) | 280/300 (93%) |
| Currency (ISO code) | 45/45 (100%) | 45/45 (100%) |
| Country (from evidence, never from language) | 45/45 (100%) | 42/45 (93%) |
| Tax lines (type + rate + amount) | 9/65 (14%) | 62/65 (95%) |
| Tax IDs read correctly | 12/58 (21%) | 55/58 (95%) |
| Line item count | 44/44 (100%) | 35/44 (80%) |
| Failures caused by extraction rules | 102 | 38 |
| Failures caused by OCR | 0 | 0 |

## 2. OCR text accuracy (scans and photos compared with the digital PDF text)

OCR confidence is not used as an accuracy score. These numbers compare the OCR text with the real text.

| Group | Files | Character accuracy | Word accuracy | Accented words (ä ö ü ß é …) | Must-read values |
|---|---|---|---|---|---|
| Austria new test (L3) | 2 | 99.5% | 98.8% | 100.0% | 14/14 |
| Canada new test (L3) | 2 | 99.2% | 99.0% | - | 8/8 |
| Canada | 4 | 98.2% | 99.3% | - | 22/22 |
| Canada new test (L4) | 2 | 98.5% | 98.3% | - | 10/10 |
| Germany new test (L4) | 2 | 99.1% | 97.8% | 92.8% | 12/12 |
| Germany new test (L3) | 2 | 98.4% | 98.5% | - | 8/8 |
| Germany held-out | 2 | 91.9% | 96.6% | 93.8% | 19/20 |
| Germany | 3 | 95.2% | 96.4% | 100.0% | 45/45 |
| France | 2 | 98.1% | 96.7% | 92.9% | 20/22 |
| India | 2 | 98.7% | 99.1% | - | 6/6 |
| UK held-out | 3 | 98.2% | 97.6% | - | 15/15 |
| UK new test (L4) | 2 | 99.2% | 98.6% | - | 12/12 |
| UK | 3 | 98.8% | 98.7% | - | 21/21 |

## 3. Extraction by country and file type (App → L1 proposed)

| Group | Important fields | Currency | Country | Tax lines | Tax IDs | Line items |
|---|---|---|---|---|---|---|
| Austria new test (L3), digital PDF | 7/7 (100%) → 6/7 (86%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 0/1 (0%) | 0/1 (0%) → 0/1 (0%) | 0/1 (0%) → 0/1 (0%) | 1/1 (100%) → 1/1 (100%) |
| Austria new test (L3), scan/photo | 14/14 (100%) → 12/14 (86%) | 2/2 (100%) → 2/2 (100%) | 2/2 (100%) → 0/2 (0%) | 0/2 (0%) → 0/2 (0%) | 0/2 (0%) → 0/2 (0%) | 2/2 (100%) → 2/2 (100%) |
| Canada new test (L3), digital PDF | 6/6 (100%) → 6/6 (100%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) |
| Canada new test (L3), scan/photo | 12/12 (100%) → 12/12 (100%) | 2/2 (100%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) |
| Canada, digital PDF | 14/14 (100%) → 14/14 (100%) | 2/2 (100%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) | 0/3 (0%) → 3/3 (100%) | 0/2 (0%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) |
| Canada, scan/photo | 28/28 (100%) → 28/28 (100%) | 4/4 (100%) → 4/4 (100%) | 4/4 (100%) → 4/4 (100%) | 0/6 (0%) → 6/6 (100%) | 0/4 (0%) → 4/4 (100%) | 4/4 (100%) → 4/4 (100%) |
| Canada new test (L4), digital PDF | 6/6 (100%) → 6/6 (100%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) | 0/2 (0%) → 2/2 (100%) | 0/1 (0%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) |
| Canada new test (L4), scan/photo | 12/12 (100%) → 12/12 (100%) | 2/2 (100%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) | 0/4 (0%) → 4/4 (100%) | 0/2 (0%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) |
| Germany new test (L4), digital PDF | 6/6 (100%) → 6/6 (100%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 1/1 (100%) → 0/1 (0%) |
| Germany new test (L4), scan/photo | 12/12 (100%) → 12/12 (100%) | 2/2 (100%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 2/2 (100%) → 0/2 (0%) |
| Germany new test (L3), digital PDF | 7/7 (100%) → 6/7 (86%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) |
| Germany new test (L3), scan/photo | 14/14 (100%) → 12/14 (86%) | 2/2 (100%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) |
| Germany held-out, digital PDF | 7/7 (100%) → 6/7 (86%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 1/1 (100%) → 0/1 (0%) |
| Germany held-out, scan/photo | 14/14 (100%) → 12/14 (86%) | 2/2 (100%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 2/2 (100%) → 0/2 (0%) |
| Germany, digital PDF | 7/7 (100%) → 7/7 (100%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) | 0/2 (0%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 1/1 (100%) → 1/1 (100%) |
| Germany, scan/photo | 21/21 (100%) → 21/21 (100%) | 3/3 (100%) → 3/3 (100%) | 3/3 (100%) → 3/3 (100%) | 0/6 (0%) → 6/6 (100%) | 0/6 (0%) → 6/6 (100%) | 3/3 (100%) → 3/3 (100%) |
| India, digital PDF | 24/24 (100%) → 24/24 (100%) | 4/4 (100%) → 4/4 (100%) | 4/4 (100%) → 4/4 (100%) | 5/5 (100%) → 5/5 (100%) | 8/8 (100%) → 8/8 (100%) | 3/3 (100%) → 3/3 (100%) |
| India, scan/photo | 12/12 (100%) → 12/12 (100%) | 2/2 (100%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) | 4/4 (100%) → 4/4 (100%) | 4/4 (100%) → 4/4 (100%) | 2/2 (100%) → 2/2 (100%) |
| UK held-out, digital PDF | 7/7 (100%) → 5/7 (71%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 0/1 (0%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) |
| UK held-out, scan/photo | 21/21 (100%) → 15/21 (71%) | 3/3 (100%) → 3/3 (100%) | 3/3 (100%) → 3/3 (100%) | 0/3 (0%) → 3/3 (100%) | 0/3 (0%) → 3/3 (100%) | 3/3 (100%) → 3/3 (100%) |
| UK new test (L4), digital PDF | 7/7 (100%) → 6/7 (86%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) | 0/2 (0%) → 2/2 (100%) | 0/2 (0%) → 2/2 (100%) | 1/1 (100%) → 0/1 (0%) |
| UK new test (L4), scan/photo | 14/14 (100%) → 12/14 (86%) | 2/2 (100%) → 2/2 (100%) | 2/2 (100%) → 2/2 (100%) | 0/4 (0%) → 4/4 (100%) | 0/4 (0%) → 4/4 (100%) | 2/2 (100%) → 0/2 (0%) |
| UK, digital PDF | 7/7 (100%) → 7/7 (100%) | 1/1 (100%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) | 0/2 (0%) → 2/2 (100%) | 0/1 (0%) → 1/1 (100%) | 1/1 (100%) → 1/1 (100%) |
| UK, scan/photo | 21/21 (100%) → 21/21 (100%) | 3/3 (100%) → 3/3 (100%) | 3/3 (100%) → 3/3 (100%) | 0/6 (0%) → 6/6 (100%) | 0/3 (0%) → 3/3 (100%) | 3/3 (100%) → 3/3 (100%) |

## 4. What caused the failures

*Rules* = the value is also wrong on the digital PDF, whose text is exact, so the extraction rules are at fault.
*OCR* = the value is right on the digital PDF but wrong on the scan/photo, so OCR misread it.

| Group | App: rules | App: OCR | L1 proposed: rules | L1 proposed: OCR |
|---|---|---|---|---|
| Austria new test (L3) | 6 | 0 | 12 | 0 |
| Canada new test (L3) | 6 | 0 | 0 | 0 |
| Canada | 15 | 0 | 0 | 0 |
| Canada new test (L4) | 9 | 0 | 0 | 0 |
| Germany new test (L4) | 6 | 0 | 3 | 0 |
| Germany new test (L3) | 6 | 0 | 3 | 0 |
| Germany held-out | 6 | 0 | 6 | 0 |
| Germany | 16 | 0 | 0 | 0 |
| India | 0 | 0 | 0 | 0 |
| UK held-out | 8 | 0 | 8 | 0 |
| UK new test (L4) | 12 | 0 | 6 | 0 |
| UK | 12 | 0 | 0 | 0 |

## 5. Tax ID validation

Format and checksum are checked offline. **Official registration is not checked** (it would send the ID
to a government service). See `TAX_ID_VALIDATION.md`.

| Tax ID in the answer key | Type | Format | Checksum | Official |
|---|---|---|---|---|
| 27AABCD1234E1Z8 | IN_GSTIN | OK | OK | not checked |
| 27AAGFG5555P1ZR | IN_GSTIN | OK | OK | not checked |
| 27AAKFS9876Q1ZT | IN_GSTIN | OK | OK | not checked |
| 29AAQFB4321K1Z6 | IN_GSTIN | OK | OK | not checked |
| 718452931RT0001 | CA_BN | OK | OK | not checked |
| 719203846RT0001 | CA_BN | OK | OK | not checked |
| 802133744RT0001 | CA_BN | OK | OK | not checked |
| 827364514RT0001 | CA_BN | OK | OK | not checked |
| ATU12345676 | AT_VAT | OK | wrong | not checked |
| DE147369255 | DE_VAT | OK | OK | not checked |
| DE273604187 | DE_VAT | OK | OK | not checked |
| DE273645199 | DE_VAT | OK | OK | not checked |
| DE309182756 | DE_VAT | OK | OK | not checked |
| DE815472932 | DE_VAT | OK | OK | not checked |
| FR44732829320 | FR_VAT | OK | OK | not checked |
| GB441729352 | GB_VAT | OK | OK | not checked |
| GB482917318 | GB_VAT | OK | OK | not checked |
| GB662015857 | GB_VAT | OK | OK | not checked |
| GB731624845 | GB_VAT | OK | OK | not checked |

## 5b. Language detection (a hint only, never used to decide the country)

- langdetect: 48/48 (100%)
- lingua: 48/48 (100%)

## 6. Speed and memory

- Loading the OCR models (once): 2.7 s
- Digital PDF: 0.0271 s per page
- Scan / photo (OCR): 3.8674 s per page on average, slowest 6.13 s
- Peak RAM of the whole run: 2455.7 MB
- Total run time: 126.7 s

## 7. Each file

### at/at-rechnung-3-scan.jpg (held-out)

scan_jpg; 5.36 s; characters 99.7%, words 98.8%; accented words 100.0%; must-read 7/7.
Accents added by the combined engine: StraBe -> Straße (1.0/0.956), Osterreich -> Österreich (1.0/0.989), Fallig -> Fällig (1.0/0.997), Rechnungsempfanger: -> Rechnungsempfänger: (1.0/1.0), fur -> für (1.0/0.981), FUR -> FÜR (1.0/1.0), Betrage -> Beträge (1.0/0.971)

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | AT-2026-0931 | ✓ AT-2026-0931 | ✓ AT-2026-0931 |
| date | 2026-12-03 | ✓ 2026-12-03 | ✓ 2026-12-03 |
| due_date | 2026-12-17 | ✓ 2026-12-17 | ✗ - *(rules)* |
| seller_name | Alpenblick Gastrotechnik GmbH (SAMPLE) | ✓ Alpenblick Gastrotechnik GmbH (SAMPLE) | ✓ Alpenblick Gastrotechnik GmbH (SAMPLE) |
| buyer_name | Café Sonnenschein KG (SAMPLE) | ✓ Café Sonnenschein KG (SAMPLE) | ✓ Café Sonnenschein KG (SAMPLE) |
| subtotal | 231.6 | ✓ 231.6 | ✓ 231.6 |
| total | 277.92 | ✓ 277.92 | ✓ 277.92 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | AT | ✓ AT | ✗ - *(rules)* |
| tax lines: 1. VAT 20% | 46.32 | ✗ - *(rules)* | ✗ - *(rules)* |
| seller_tax_id | ATU12345676 | ✗ - *(rules)* | ✗ - *(rules)* |
| line items: count | 2 | ✓ 2 | ✓ 2 |

### at/at-rechnung-3-scan.pdf (held-out)

scan_pdf; 4.99 s; characters 99.2%, words 98.8%; accented words 100.0%; must-read 7/7.
Accents added by the combined engine: StraBe -> Straße (1.0/0.914), Osterreich -> Österreich (1.0/0.996), Fallig -> Fällig (1.0/0.996), Rechnungsempfanger: -> Rechnungsempfänger: (1.0/1.0), fur -> für (1.0/0.966), FUR -> FÜR (1.0/1.0), Betrage -> Beträge (1.0/0.996)

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | AT-2026-0931 | ✓ AT-2026-0931 | ✓ AT-2026-0931 |
| date | 2026-12-03 | ✓ 2026-12-03 | ✓ 2026-12-03 |
| due_date | 2026-12-17 | ✓ 2026-12-17 | ✗ - *(rules)* |
| seller_name | Alpenblick Gastrotechnik GmbH (SAMPLE) | ✓ Alpenblick Gastrotechnik GmbH (SAMPLE) | ✓ Alpenblick Gastrotechnik GmbH (SAMPLE) |
| buyer_name | Café Sonnenschein KG (SAMPLE) | ✓ Café Sonnenschein KG (SAMPLE) | ✓ Café Sonnenschein KG (SAMPLE) |
| subtotal | 231.6 | ✓ 231.6 | ✓ 231.6 |
| total | 277.92 | ✓ 277.92 | ✓ 277.92 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | AT | ✓ AT | ✗ - *(rules)* |
| tax lines: 1. VAT 20% | 46.32 | ✗ - *(rules)* | ✗ - *(rules)* |
| seller_tax_id | ATU12345676 | ✗ - *(rules)* | ✗ - *(rules)* |
| line items: count | 2 | ✓ 2 | ✓ 2 |

### at/at-rechnung-3.pdf (held-out)

digital_pdf; 0.03 s; characters 100.0%, words 100.0%; accented words 100.0%; must-read 7/7.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | AT-2026-0931 | ✓ AT-2026-0931 | ✓ AT-2026-0931 |
| date | 2026-12-03 | ✓ 2026-12-03 | ✓ 2026-12-03 |
| due_date | 2026-12-17 | ✓ 2026-12-17 | ✗ - *(rules)* |
| seller_name | Alpenblick Gastrotechnik GmbH (SAMPLE) | ✓ Alpenblick Gastrotechnik GmbH (SAMPLE) | ✓ Alpenblick Gastrotechnik GmbH (SAMPLE) |
| buyer_name | Café Sonnenschein KG (SAMPLE) | ✓ Café Sonnenschein KG (SAMPLE) | ✓ Café Sonnenschein KG (SAMPLE) |
| subtotal | 231.6 | ✓ 231.6 | ✓ 231.6 |
| total | 277.92 | ✓ 277.92 | ✓ 277.92 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | AT | ✓ AT | ✗ - *(rules)* |
| tax lines: 1. VAT 20% | 46.32 | ✗ - *(rules)* | ✗ - *(rules)* |
| seller_tax_id | ATU12345676 | ✗ - *(rules)* | ✗ - *(rules)* |
| line items: count | 2 | ✓ 2 | ✓ 2 |

### ca/ca-ab-invoice-3-scan.jpg (held-out)

scan_jpg; 3.92 s; characters 99.2%, words 99.0%; must-read 4/4.
Marked yellow by the app (please check): date: '05/12/2026' can be day/month or month/day; read as 2026-12-05

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | PPS-2291 | ✓ PPS-2291 | ✓ PPS-2291 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| seller_name | Prairie Peak Property Services Ltd. (SAMPLE) | ✓ Prairie Peak Property Services Ltd. (SAMPLE) | ✓ Prairie Peak Property Services Ltd. (SAMPLE) |
| buyer_name | Bow River Dental Clinic (SAMPLE) | ✓ Bow River Dental Clinic (SAMPLE) | ✓ Bow River Dental Clinic (SAMPLE) |
| subtotal | 585.0 | ✓ 585.0 | ✓ 585.0 |
| total | 614.25 | ✓ 614.25 | ✓ 614.25 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. GST 5% | 29.25 | ✗ - *(rules)* | ✓ 29.25 |
| seller_tax_id | 827364514RT0001 | ✗ - *(rules)* | ✓ 827364514RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `827364514RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-ab-invoice-3-scan.pdf (held-out)

scan_pdf; 3.84 s; characters 99.2%, words 99.0%; must-read 4/4.
Marked yellow by the app (please check): date: '05/12/2026' can be day/month or month/day; read as 2026-12-05

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | PPS-2291 | ✓ PPS-2291 | ✓ PPS-2291 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| seller_name | Prairie Peak Property Services Ltd. (SAMPLE) | ✓ Prairie Peak Property Services Ltd. (SAMPLE) | ✓ Prairie Peak Property Services Ltd. (SAMPLE) |
| buyer_name | Bow River Dental Clinic (SAMPLE) | ✓ Bow River Dental Clinic (SAMPLE) | ✓ Bow River Dental Clinic (SAMPLE) |
| subtotal | 585.0 | ✓ 585.0 | ✓ 585.0 |
| total | 614.25 | ✓ 614.25 | ✓ 614.25 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. GST 5% | 29.25 | ✗ - *(rules)* | ✓ 29.25 |
| seller_tax_id | 827364514RT0001 | ✗ - *(rules)* | ✓ 827364514RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `827364514RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-ab-invoice-3.pdf (held-out)

digital_pdf; 0.02 s; characters 100.0%, words 100.0%; must-read 4/4.
Marked yellow by the app (please check): date: '05/12/2026' can be day/month or month/day; read as 2026-12-05

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | PPS-2291 | ✓ PPS-2291 | ✓ PPS-2291 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| seller_name | Prairie Peak Property Services Ltd. (SAMPLE) | ✓ Prairie Peak Property Services Ltd. (SAMPLE) | ✓ Prairie Peak Property Services Ltd. (SAMPLE) |
| buyer_name | Bow River Dental Clinic (SAMPLE) | ✓ Bow River Dental Clinic (SAMPLE) | ✓ Bow River Dental Clinic (SAMPLE) |
| subtotal | 585.0 | ✓ 585.0 | ✓ 585.0 |
| total | 614.25 | ✓ 614.25 | ✓ 614.25 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. GST 5% | 29.25 | ✗ - *(rules)* | ✓ 29.25 |
| seller_tax_id | 827364514RT0001 | ✗ - *(rules)* | ✓ 827364514RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `827364514RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-bc-invoice-scan.jpg

scan_jpg; 3.64 s; characters 97.4%, words 99.0%; must-read 6/6.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | CCO-10477 | ✓ CCO-10477 | ✓ CCO-10477 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Cedar Coast Office Supply Inc. (SAMPLE) | ✓ Cedar Coast Office Supply Inc. (SAMPLE) | ✓ Cedar Coast Office Supply Inc. (SAMPLE) |
| buyer_name | Maple Ridge Accounting Ltd. (SAMPLE) | ✓ Maple Ridge Accounting Ltd. (SAMPLE) | ✓ Maple Ridge Accounting Ltd. (SAMPLE) |
| subtotal | 343.48 | ✓ 343.48 | ✓ 343.48 |
| total | 384.69 | ✓ 384.69 | ✓ 384.69 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. GST 5% | 17.17 | ✗ - *(rules)* | ✓ 17.17 |
| tax lines: 2. PST 7% | 24.04 | ✗ - *(rules)* | ✓ 24.04 |
| seller_tax_id | 718452931RT0001 | ✗ - *(rules)* | ✓ 718452931RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `718452931RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-bc-invoice-scan.pdf

scan_pdf; 3.6 s; characters 97.9%, words 99.0%; must-read 6/6.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | CCO-10477 | ✓ CCO-10477 | ✓ CCO-10477 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Cedar Coast Office Supply Inc. (SAMPLE) | ✓ Cedar Coast Office Supply Inc. (SAMPLE) | ✓ Cedar Coast Office Supply Inc. (SAMPLE) |
| buyer_name | Maple Ridge Accounting Ltd. (SAMPLE) | ✓ Maple Ridge Accounting Ltd. (SAMPLE) | ✓ Maple Ridge Accounting Ltd. (SAMPLE) |
| subtotal | 343.48 | ✓ 343.48 | ✓ 343.48 |
| total | 384.69 | ✓ 384.69 | ✓ 384.69 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. GST 5% | 17.17 | ✗ - *(rules)* | ✓ 17.17 |
| tax lines: 2. PST 7% | 24.04 | ✗ - *(rules)* | ✓ 24.04 |
| seller_tax_id | 718452931RT0001 | ✗ - *(rules)* | ✓ 718452931RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `718452931RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-bc-invoice.pdf

digital_pdf; 0.03 s; characters 100.0%, words 100.0%; must-read 6/6.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | CCO-10477 | ✓ CCO-10477 | ✓ CCO-10477 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Cedar Coast Office Supply Inc. (SAMPLE) | ✓ Cedar Coast Office Supply Inc. (SAMPLE) | ✓ Cedar Coast Office Supply Inc. (SAMPLE) |
| buyer_name | Maple Ridge Accounting Ltd. (SAMPLE) | ✓ Maple Ridge Accounting Ltd. (SAMPLE) | ✓ Maple Ridge Accounting Ltd. (SAMPLE) |
| subtotal | 343.48 | ✓ 343.48 | ✓ 343.48 |
| total | 384.69 | ✓ 384.69 | ✓ 384.69 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. GST 5% | 17.17 | ✗ - *(rules)* | ✓ 17.17 |
| tax lines: 2. PST 7% | 24.04 | ✗ - *(rules)* | ✓ 24.04 |
| seller_tax_id | 718452931RT0001 | ✗ - *(rules)* | ✓ 718452931RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `718452931RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-on-invoice-scan.jpg

scan_jpg; 3.27 s; characters 98.6%, words 99.0%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | GL-2026-311 | ✓ GL-2026-311 | ✓ GL-2026-311 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Great Lakes IT Services Inc. (SAMPLE) | ✓ Great Lakes IT Services Inc. (SAMPLE) | ✓ Great Lakes IT Services Inc. (SAMPLE) |
| buyer_name | Northern Pine Retail Corp. (SAMPLE) | ✓ Northern Pine Retail Corp. (SAMPLE) | ✓ Northern Pine Retail Corp. (SAMPLE) |
| subtotal | 1650.0 | ✓ 1650.0 | ✓ 1650.0 |
| total | 1864.5 | ✓ 1864.5 | ✓ 1864.5 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. HST 13% | 214.5 | ✗ - *(rules)* | ✓ 214.5 |
| seller_tax_id | 802133744RT0001 | ✗ - *(rules)* | ✓ 802133744RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `802133744RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-on-invoice-scan.pdf

scan_pdf; 3.87 s; characters 99.0%, words 100.0%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | GL-2026-311 | ✓ GL-2026-311 | ✓ GL-2026-311 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Great Lakes IT Services Inc. (SAMPLE) | ✓ Great Lakes IT Services Inc. (SAMPLE) | ✓ Great Lakes IT Services Inc. (SAMPLE) |
| buyer_name | Northern Pine Retail Corp. (SAMPLE) | ✓ Northern Pine Retail Corp. (SAMPLE) | ✓ Northern Pine Retail Corp. (SAMPLE) |
| subtotal | 1650.0 | ✓ 1650.0 | ✓ 1650.0 |
| total | 1864.5 | ✓ 1864.5 | ✓ 1864.5 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. HST 13% | 214.5 | ✗ - *(rules)* | ✓ 214.5 |
| seller_tax_id | 802133744RT0001 | ✗ - *(rules)* | ✓ 802133744RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `802133744RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-on-invoice.pdf

digital_pdf; 0.03 s; characters 100.0%, words 100.0%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | GL-2026-311 | ✓ GL-2026-311 | ✓ GL-2026-311 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Great Lakes IT Services Inc. (SAMPLE) | ✓ Great Lakes IT Services Inc. (SAMPLE) | ✓ Great Lakes IT Services Inc. (SAMPLE) |
| buyer_name | Northern Pine Retail Corp. (SAMPLE) | ✓ Northern Pine Retail Corp. (SAMPLE) | ✓ Northern Pine Retail Corp. (SAMPLE) |
| subtotal | 1650.0 | ✓ 1650.0 | ✓ 1650.0 |
| total | 1864.5 | ✓ 1864.5 | ✓ 1864.5 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. HST 13% | 214.5 | ✗ - *(rules)* | ✓ 214.5 |
| seller_tax_id | 802133744RT0001 | ✗ - *(rules)* | ✓ 802133744RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `802133744RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-qc-invoice-5-scan.jpg (held-out)

scan_jpg; 3.02 s; characters 98.6%, words 98.9%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | ASL-2026-118 | ✓ ASL-2026-118 | ✓ ASL-2026-118 |
| date | 2026-12-04 | ✓ 2026-12-04 | ✓ 2026-12-04 |
| seller_name | Atelier Saint-Laurent Inc. (SAMPLE) | ✓ Atelier Saint-Laurent Inc. (SAMPLE) | ✓ Atelier Saint-Laurent Inc. (SAMPLE) |
| buyer_name | Plateau Coworking (SAMPLE) | ✓ Plateau Coworking (SAMPLE) | ✓ Plateau Coworking (SAMPLE) |
| subtotal | 234.5 | ✓ 234.5 | ✓ 234.5 |
| total | 269.62 | ✓ 269.62 | ✓ 269.62 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. GST 5% | 11.73 | ✗ - *(rules)* | ✓ 11.73 |
| tax lines: 2. QST 9.975% | 23.39 | ✗ - *(rules)* | ✓ 23.39 |
| seller_tax_id | 719203846RT0001 | ✗ - *(rules)* | ✓ 719203846RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `719203846RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-qc-invoice-5-scan.pdf (held-out)

scan_pdf; 2.67 s; characters 98.3%, words 97.8%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | ASL-2026-118 | ✓ ASL-2026-118 | ✓ ASL-2026-118 |
| date | 2026-12-04 | ✓ 2026-12-04 | ✓ 2026-12-04 |
| seller_name | Atelier Saint-Laurent Inc. (SAMPLE) | ✓ Atelier Saint-Laurent Inc. (SAMPLE) | ✓ Atelier Saint-Laurent Inc. (SAMPLE) |
| buyer_name | Plateau Coworking (SAMPLE) | ✓ Plateau Coworking (SAMPLE) | ✓ Plateau Coworking (SAMPLE) |
| subtotal | 234.5 | ✓ 234.5 | ✓ 234.5 |
| total | 269.62 | ✓ 269.62 | ✓ 269.62 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. GST 5% | 11.73 | ✗ - *(rules)* | ✓ 11.73 |
| tax lines: 2. QST 9.975% | 23.39 | ✗ - *(rules)* | ✓ 23.39 |
| seller_tax_id | 719203846RT0001 | ✗ - *(rules)* | ✓ 719203846RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `719203846RT0001`: format OK, checksum OK, official registration not checked.

### ca/ca-qc-invoice-5.pdf (held-out)

digital_pdf; 0.02 s; characters 100.0%, words 100.0%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | ASL-2026-118 | ✓ ASL-2026-118 | ✓ ASL-2026-118 |
| date | 2026-12-04 | ✓ 2026-12-04 | ✓ 2026-12-04 |
| seller_name | Atelier Saint-Laurent Inc. (SAMPLE) | ✓ Atelier Saint-Laurent Inc. (SAMPLE) | ✓ Atelier Saint-Laurent Inc. (SAMPLE) |
| buyer_name | Plateau Coworking (SAMPLE) | ✓ Plateau Coworking (SAMPLE) | ✓ Plateau Coworking (SAMPLE) |
| subtotal | 234.5 | ✓ 234.5 | ✓ 234.5 |
| total | 269.62 | ✓ 269.62 | ✓ 269.62 |
| currency | CAD | ✓ CAD | ✓ CAD |
| country: country | CA | ✓ CA | ✓ CA |
| tax lines: 1. GST 5% | 11.73 | ✗ - *(rules)* | ✓ 11.73 |
| tax lines: 2. QST 9.975% | 23.39 | ✗ - *(rules)* | ✓ 23.39 |
| seller_tax_id | 719203846RT0001 | ✗ - *(rules)* | ✓ 719203846RT0001 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `719203846RT0001`: format OK, checksum OK, official registration not checked.

### de/de-brutto-5-scan.jpg (held-out)

scan_jpg; 4.85 s; characters 98.8%, words 98.9%; accented words 100.0%; must-read 6/6.
Accents added by the combined engine: StraBe -> Straße (1.0/0.91), Backer -> Bäcker (1.0/0.997), Lutzner -> Lützner (1.0/0.997), StraBe -> Straße (1.0/0.899), Bremsbelage -> Bremsbeläge (1.0/0.978), FUR -> FÜR (1.0/1.0), SOFTWARETESTS -> SOFTWÄRETESTS (0.968/1.0), Betrage -> Beträge (1.0/0.986)

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RW-26-0457 | ✓ RW-26-0457 | ✓ RW-26-0457 |
| date | 2026-12-07 | ✓ 2026-12-07 | ✓ 2026-12-07 |
| seller_name | Radwerk Lindenau (SAMPLE) | ✓ Radwerk Lindenau (SAMPLE) | ✓ Radwerk Lindenau (SAMPLE) |
| buyer_name | Jonas Bäcker (SAMPLE) | ✓ Jonas Bäcker (SAMPLE) | ✓ Jonas Bäcker (SAMPLE) |
| subtotal | 54.37 | ✓ 54.37 | ✓ 54.37 |
| total | 64.7 | ✓ 64.7 | ✓ 64.7 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 10.33 | ✗ - *(rules)* | ✓ 10.33 |
| seller_tax_id | DE309182756 | ✗ - *(rules)* | ✓ DE309182756 |
| line items: count | 3 | ✓ 3 | ✗ 0 *(rules)* |

L1 proposed, seller_tax_id `DE309182756`: format OK, checksum OK, official registration not checked.

### de/de-brutto-5-scan.pdf (held-out)

scan_pdf; 4.56 s; characters 99.3%, words 96.7%; accented words 85.7%; must-read 6/6.
Accents added by the combined engine: Backer -> Bäcker (1.0/0.996), Lutzner -> Lützner (1.0/0.992), StraBe -> Straße (1.0/0.905), Bremsbelage -> Bremsbeläge (1.0/0.967), FUR -> FÜR (1.0/1.0), Betrage -> Beträge (1.0/0.997)

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RW-26-0457 | ✓ RW-26-0457 | ✓ RW-26-0457 |
| date | 2026-12-07 | ✓ 2026-12-07 | ✓ 2026-12-07 |
| seller_name | Radwerk Lindenau (SAMPLE) | ✓ Radwerk Lindenau (SAMPLE) | ✓ Radwerk Lindenau (SAMPLE) |
| buyer_name | Jonas Bäcker (SAMPLE) | ✓ Jonas Bäcker (SAMPLE) | ✓ Jonas Bäcker (SAMPLE) |
| subtotal | 54.37 | ✓ 54.37 | ✓ 54.37 |
| total | 64.7 | ✓ 64.7 | ✓ 64.7 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 10.33 | ✗ - *(rules)* | ✓ 10.33 |
| seller_tax_id | DE309182756 | ✗ - *(rules)* | ✓ DE309182756 |
| line items: count | 3 | ✓ 3 | ✗ 0 *(rules)* |

L1 proposed, seller_tax_id `DE309182756`: format OK, checksum OK, official registration not checked.

### de/de-brutto-5.pdf (held-out)

digital_pdf; 0.02 s; characters 100.0%, words 100.0%; accented words 100.0%; must-read 6/6.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RW-26-0457 | ✓ RW-26-0457 | ✓ RW-26-0457 |
| date | 2026-12-07 | ✓ 2026-12-07 | ✓ 2026-12-07 |
| seller_name | Radwerk Lindenau (SAMPLE) | ✓ Radwerk Lindenau (SAMPLE) | ✓ Radwerk Lindenau (SAMPLE) |
| buyer_name | Jonas Bäcker (SAMPLE) | ✓ Jonas Bäcker (SAMPLE) | ✓ Jonas Bäcker (SAMPLE) |
| subtotal | 54.37 | ✓ 54.37 | ✓ 54.37 |
| total | 64.7 | ✓ 64.7 | ✓ 64.7 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 10.33 | ✗ - *(rules)* | ✓ 10.33 |
| seller_tax_id | DE309182756 | ✗ - *(rules)* | ✓ DE309182756 |
| line items: count | 3 | ✓ 3 | ✗ 0 *(rules)* |

L1 proposed, seller_tax_id `DE309182756`: format OK, checksum OK, official registration not checked.

### de/de-english-invoice-4-scan.jpg (held-out)

scan_jpg; 3.12 s; characters 98.7%, words 99.0%; must-read 4/4.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RS-26-1184 | ✓ RS-26-1184 | ✓ RS-26-1184 |
| date | 2026-12-09 | ✓ 2026-12-09 | ✓ 2026-12-09 |
| due_date | 2027-01-08 | ✓ 2027-01-08 | ✓ 2027-01-08 |
| seller_name | Rheintal Sensorik GmbH (SAMPLE) | ✓ Rheintal Sensorik GmbH (SAMPLE) | ✓ Rheintal Sensorik GmbH (SAMPLE) |
| buyer_name | Northgate Automation B.V. (SAMPLE) | ✓ Northgate Automation B.V. (SAMPLE) | ✓ Northgate Automation B.V. (SAMPLE) |
| subtotal | 1105.0 | ✓ 1105.0 | ✗ - *(rules)* |
| total | 1314.95 | ✓ 1314.95 | ✓ 1314.95 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 209.95 | ✗ - *(rules)* | ✓ 209.95 |
| seller_tax_id | DE273645199 | ✗ - *(rules)* | ✓ DE273645199 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `DE273645199`: format OK, checksum OK, official registration not checked.

### de/de-english-invoice-4-scan.pdf (held-out)

scan_pdf; 3.38 s; characters 98.2%, words 98.0%; must-read 4/4.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RS-26-1184 | ✓ RS-26-1184 | ✓ RS-26-1184 |
| date | 2026-12-09 | ✓ 2026-12-09 | ✓ 2026-12-09 |
| due_date | 2027-01-08 | ✓ 2027-01-08 | ✓ 2027-01-08 |
| seller_name | Rheintal Sensorik GmbH (SAMPLE) | ✓ Rheintal Sensorik GmbH (SAMPLE) | ✓ Rheintal Sensorik GmbH (SAMPLE) |
| buyer_name | Northgate Automation B.V. (SAMPLE) | ✓ Northgate Automation B.V. (SAMPLE) | ✓ Northgate Automation B.V. (SAMPLE) |
| subtotal | 1105.0 | ✓ 1105.0 | ✗ - *(rules)* |
| total | 1314.95 | ✓ 1314.95 | ✓ 1314.95 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 209.95 | ✗ - *(rules)* | ✓ 209.95 |
| seller_tax_id | DE273645199 | ✗ - *(rules)* | ✓ DE273645199 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `DE273645199`: format OK, checksum OK, official registration not checked.

### de/de-english-invoice-4.pdf (held-out)

digital_pdf; 0.02 s; characters 100.0%, words 100.0%; must-read 4/4.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RS-26-1184 | ✓ RS-26-1184 | ✓ RS-26-1184 |
| date | 2026-12-09 | ✓ 2026-12-09 | ✓ 2026-12-09 |
| due_date | 2027-01-08 | ✓ 2027-01-08 | ✓ 2027-01-08 |
| seller_name | Rheintal Sensorik GmbH (SAMPLE) | ✓ Rheintal Sensorik GmbH (SAMPLE) | ✓ Rheintal Sensorik GmbH (SAMPLE) |
| buyer_name | Northgate Automation B.V. (SAMPLE) | ✓ Northgate Automation B.V. (SAMPLE) | ✓ Northgate Automation B.V. (SAMPLE) |
| subtotal | 1105.0 | ✓ 1105.0 | ✗ - *(rules)* |
| total | 1314.95 | ✓ 1314.95 | ✓ 1314.95 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 209.95 | ✗ - *(rules)* | ✓ 209.95 |
| seller_tax_id | DE273645199 | ✗ - *(rules)* | ✓ DE273645199 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `DE273645199`: format OK, checksum OK, official registration not checked.

### de/de-rechnung-2-scan.jpg (held-out)

scan_jpg; 4.95 s; characters 91.9%, words 97.7%; accented words 100.0%; must-read 10/10.
Accents added by the combined engine: Koln -> Köln (1.0/0.883), Muller -> Müller (1.0/0.999), Konigsallee -> Königsallee (1.0/0.997), Dusseldorf -> Düsseldorf (1.0/0.999), neutralweis -> neutralweiß (1.0/0.985), uberweisen -> überweisen (1.0/0.998), FUR -> FÜR (1.0/0.999), Betrage -> Beträge (1.0/0.999)

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | 2026/00517 | ✓ 2026/00517 | ✓ 2026/00517 |
| date | 2026-11-28 | ✓ 2026-11-28 | ✓ 2026-11-28 |
| due_date | 2026-12-12 | ✓ 2026-12-12 | ✗ - *(rules)* |
| seller_name | Hoffmann Elektrotechnik e.K. (SAMPLE) | ✓ Hoffmann Elektrotechnik e.K. (SAMPLE) | ✓ Hoffmann Elektrotechnik e.K. (SAMPLE) |
| buyer_name | Müller Gastronomie GmbH (SAMPLE) | ✓ Müller Gastronomie GmbH (SAMPLE) | ✓ Müller Gastronomie GmbH (SAMPLE) |
| subtotal | 1657.0 | ✓ 1657.0 | ✓ 1657.0 |
| total | 1971.83 | ✓ 1971.83 | ✓ 1971.83 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 314.83 | ✗ - *(rules)* | ✓ 314.83 |
| seller_tax_id | DE147369255 | ✗ - *(rules)* | ✓ DE147369255 |
| line items: count | 2 | ✓ 2 | ✗ 0 *(rules)* |

L1 proposed, seller_tax_id `DE147369255`: format OK, checksum OK, official registration not checked.

### de/de-rechnung-2-scan.pdf (held-out)

scan_pdf; 4.4 s; characters 91.9%, words 95.5%; accented words 87.5%; must-read 9/10.
Accents added by the combined engine: Koln -> Köln (1.0/0.969), Muller -> Müller (1.0/0.996), Konigsallee -> Königsallee (1.0/0.997), Dusseldorf -> Düsseldorf (1.0/0.998), uberweisen -> überweisen (1.0/0.996), FUR -> FÜR (1.0/0.981), Betrage -> Beträge (1.0/0.999)
OCR did not read: `neutralweiß`

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | 2026/00517 | ✓ 2026/00517 | ✓ 2026/00517 |
| date | 2026-11-28 | ✓ 2026-11-28 | ✓ 2026-11-28 |
| due_date | 2026-12-12 | ✓ 2026-12-12 | ✗ - *(rules)* |
| seller_name | Hoffmann Elektrotechnik e.K. (SAMPLE) | ✓ Hoffmann Elektrotechnik e.K. (SAMPLE) | ✓ Hoffmann Elektrotechnik e.K. (SAMPLE) |
| buyer_name | Müller Gastronomie GmbH (SAMPLE) | ✓ Müller Gastronomie GmbH (SAMPLE) | ✓ Müller Gastronomie GmbH (SAMPLE) |
| subtotal | 1657.0 | ✓ 1657.0 | ✓ 1657.0 |
| total | 1971.83 | ✓ 1971.83 | ✓ 1971.83 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 314.83 | ✗ - *(rules)* | ✓ 314.83 |
| seller_tax_id | DE147369255 | ✗ - *(rules)* | ✓ DE147369255 |
| line items: count | 2 | ✓ 2 | ✗ 0 *(rules)* |

L1 proposed, seller_tax_id `DE147369255`: format OK, checksum OK, official registration not checked.

### de/de-rechnung-2.pdf (held-out)

digital_pdf; 0.02 s; characters 100.0%, words 100.0%; accented words 100.0%; must-read 10/10.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | 2026/00517 | ✓ 2026/00517 | ✓ 2026/00517 |
| date | 2026-11-28 | ✓ 2026-11-28 | ✓ 2026-11-28 |
| due_date | 2026-12-12 | ✓ 2026-12-12 | ✗ - *(rules)* |
| seller_name | Hoffmann Elektrotechnik e.K. (SAMPLE) | ✓ Hoffmann Elektrotechnik e.K. (SAMPLE) | ✓ Hoffmann Elektrotechnik e.K. (SAMPLE) |
| buyer_name | Müller Gastronomie GmbH (SAMPLE) | ✓ Müller Gastronomie GmbH (SAMPLE) | ✓ Müller Gastronomie GmbH (SAMPLE) |
| subtotal | 1657.0 | ✓ 1657.0 | ✓ 1657.0 |
| total | 1971.83 | ✓ 1971.83 | ✓ 1971.83 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 314.83 | ✗ - *(rules)* | ✓ 314.83 |
| seller_tax_id | DE147369255 | ✗ - *(rules)* | ✓ DE147369255 |
| line items: count | 2 | ✓ 2 | ✗ 0 *(rules)* |

L1 proposed, seller_tax_id `DE147369255`: format OK, checksum OK, official registration not checked.

### de/de-rechnung-photo.jpg

photo_jpg; 5.7 s; characters 93.2%, words 95.4%; accented words 100.0%; must-read 15/15.
Accents added by the combined engine: Burobedarf -> Bürobedarf (1.0/1.0), MusterstraBe -> Musterstraße (0.999/0.989), Falligkeitsdatum: -> Fälligkeitsdatum: (0.998/0.999), Rechnungsempfanger: -> Rechnungsempfänger: (0.991/0.996), Schafer -> Schäfer (1.0/0.994), Sohne -> Söhne (1.0/0.98), HauptstraBe -> Hauptstraße (0.997/0.954), Munchen -> München (1.0/0.998), Stuck) -> Stück) (1.0/0.998), Buchfuhrung -> Buchführung (1.0/0.997), fur -> für (1.0/0.987), FUR -> FÜR (0.956/0.998), Betrage -> Beträge (1.0/0.999)

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RE-2026-1042 | ✓ RE-2026-1042 | ✓ RE-2026-1042 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2026-12-19 | ✓ 2026-12-19 | ✓ 2026-12-19 |
| seller_name | Bergmann Bürobedarf GmbH (SAMPLE) | ✓ Bergmann Bürobedarf GmbH (SAMPLE) | ✓ Bergmann Bürobedarf GmbH (SAMPLE) |
| buyer_name | Schäfer & Söhne Handels KG (SAMPLE) | ✓ Schäfer & Söhne Handels KG (SAMPLE) | ✓ Schäfer & Söhne Handels KG (SAMPLE) |
| subtotal | 201.4 | ✓ 201.4 | ✓ 201.4 |
| total | 234.88 | ✓ 234.88 | ✓ 234.88 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 30.69 | ✗ - *(rules)* | ✓ 30.69 |
| tax lines: 2. VAT 7% | 2.79 | ✗ - *(rules)* | ✓ 2.79 |
| seller_tax_id | DE815472932 | ✗ - *(rules)* | ✓ DE815472932 |
| buyer_tax_id | DE273604187 | ✗ - *(rules)* | ✓ DE273604187 |
| line items: count | 3 | ✓ 3 | ✓ 3 |

L1 proposed, seller_tax_id `DE815472932`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `DE273604187`: format OK, checksum OK, official registration not checked.

### de/de-rechnung-scan.jpg

scan_jpg; 5.26 s; characters 99.5%, words 96.9%; accented words 100.0%; must-read 15/15.
Accents added by the combined engine: Burobedarf -> Bürobedarf (1.0/1.0), MusterstraBe -> Musterstraße (1.0/0.95), Falligkeitsdatum: -> Fälligkeitsdatum: (1.0/0.982), Rechnungsempfanger: -> Rechnungsempfänger: (1.0/0.987), Schafer -> Schäfer (1.0/0.997), Sohne -> Söhne (1.0/0.999), HauptstraBe -> Hauptstraße (1.0/0.963), Munchen -> München (1.0/0.999), Stuck) -> Stück) (1.0/0.995), Buchfuhrung -> Buchführung (1.0/0.999), fur -> für (1.0/0.994), FUR -> FÜR (1.0/0.999), Betrage -> Beträge (1.0/0.999)

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RE-2026-1042 | ✓ RE-2026-1042 | ✓ RE-2026-1042 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2026-12-19 | ✓ 2026-12-19 | ✓ 2026-12-19 |
| seller_name | Bergmann Bürobedarf GmbH (SAMPLE) | ✓ Bergmann Bürobedarf GmbH (SAMPLE) | ✓ Bergmann Bürobedarf GmbH (SAMPLE) |
| buyer_name | Schäfer & Söhne Handels KG (SAMPLE) | ✓ Schäfer & Söhne Handels KG (SAMPLE) | ✓ Schäfer & Söhne Handels KG (SAMPLE) |
| subtotal | 201.4 | ✓ 201.4 | ✓ 201.4 |
| total | 234.88 | ✓ 234.88 | ✓ 234.88 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 30.69 | ✗ - *(rules)* | ✓ 30.69 |
| tax lines: 2. VAT 7% | 2.79 | ✗ - *(rules)* | ✓ 2.79 |
| seller_tax_id | DE815472932 | ✗ - *(rules)* | ✓ DE815472932 |
| buyer_tax_id | DE273604187 | ✗ - *(rules)* | ✓ DE273604187 |
| line items: count | 3 | ✓ 3 | ✓ 3 |

L1 proposed, seller_tax_id `DE815472932`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `DE273604187`: format OK, checksum OK, official registration not checked.

### de/de-rechnung-scan.pdf

scan_pdf; 6.13 s; characters 92.9%, words 96.9%; accented words 100.0%; must-read 15/15.
Accents added by the combined engine: Burobedarf -> Bürobedarf (1.0/1.0), MusterstraBe -> Musterstraße (1.0/0.971), Falligkeitsdatum: -> Fälligkeitsdatum: (1.0/0.983), Rechnungsempfanger: -> Rechnungsempfänger: (1.0/0.978), Schafer -> Schäfer (1.0/0.995), Sohne -> Söhne (1.0/0.978), HauptstraBe -> Hauptstraße (0.985/0.938), Munchen, -> München, (1.0/0.933), Stuck) -> Stück) (1.0/0.998), Buchfuhrung -> Buchführung (1.0/0.999), fur -> für (1.0/0.998), FUR -> FÜR (1.0/1.0), Betrage -> Beträge (1.0/0.999)

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RE-2026-1042 | ✓ RE-2026-1042 | ✓ RE-2026-1042 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2026-12-19 | ✓ 2026-12-19 | ✓ 2026-12-19 |
| seller_name | Bergmann Bürobedarf GmbH (SAMPLE) | ✓ Bergmann Bürobedarf GmbH (SAMPLE) | ✓ Bergmann Bürobedarf GmbH (SAMPLE) |
| buyer_name | Schäfer & Söhne Handels KG (SAMPLE) | ✓ Schäfer & Söhne Handels KG (SAMPLE) | ✓ Schäfer & Söhne Handels KG (SAMPLE) |
| subtotal | 201.4 | ✓ 201.4 | ✓ 201.4 |
| total | 234.88 | ✓ 234.88 | ✓ 234.88 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 30.69 | ✗ - *(rules)* | ✓ 30.69 |
| tax lines: 2. VAT 7% | 2.79 | ✗ - *(rules)* | ✓ 2.79 |
| seller_tax_id | DE815472932 | ✗ - *(rules)* | ✓ DE815472932 |
| buyer_tax_id | DE273604187 | ✗ - *(rules)* | ✓ DE273604187 |
| line items: count | 3 | ✓ 3 | ✓ 3 |

L1 proposed, seller_tax_id `DE815472932`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `DE273604187`: format OK, checksum OK, official registration not checked.

### de/de-rechnung.pdf

digital_pdf; 0.04 s; characters 100.0%, words 100.0%; accented words 100.0%; must-read 15/15.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | RE-2026-1042 | ✓ RE-2026-1042 | ✓ RE-2026-1042 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2026-12-19 | ✓ 2026-12-19 | ✓ 2026-12-19 |
| seller_name | Bergmann Bürobedarf GmbH (SAMPLE) | ✓ Bergmann Bürobedarf GmbH (SAMPLE) | ✓ Bergmann Bürobedarf GmbH (SAMPLE) |
| buyer_name | Schäfer & Söhne Handels KG (SAMPLE) | ✓ Schäfer & Söhne Handels KG (SAMPLE) | ✓ Schäfer & Söhne Handels KG (SAMPLE) |
| subtotal | 201.4 | ✓ 201.4 | ✓ 201.4 |
| total | 234.88 | ✓ 234.88 | ✓ 234.88 |
| currency | EUR | ✓ EUR | ✓ EUR |
| country: country | DE | ✓ DE | ✓ DE |
| tax lines: 1. VAT 19% | 30.69 | ✗ - *(rules)* | ✓ 30.69 |
| tax lines: 2. VAT 7% | 2.79 | ✗ - *(rules)* | ✓ 2.79 |
| seller_tax_id | DE815472932 | ✗ - *(rules)* | ✓ DE815472932 |
| buyer_tax_id | DE273604187 | ✗ - *(rules)* | ✓ DE273604187 |
| line items: count | 3 | ✓ 3 | ✓ 3 |

L1 proposed, seller_tax_id `DE815472932`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `DE273604187`: format OK, checksum OK, official registration not checked.

### fr/fr-facture-scan.jpg

scan_jpg; 2.99 s; characters 97.6%, words 96.2%; accented words 92.9%; must-read 10/11.
OCR did not read: `œuvre`

### fr/fr-facture-scan.pdf

scan_pdf; 3.47 s; characters 98.5%, words 97.1%; accented words 92.9%; must-read 10/11.
OCR did not read: `œuvre`

### fr/fr-facture.pdf

digital_pdf; 0.03 s; characters 100.0%, words 100.0%; accented words 100.0%; must-read 11/11.

### india/sample-payment-receipt.pdf

digital_pdf; 0.02 s; must-read 3/3.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | SST/RCPT/0291 | ✓ SST/RCPT/0291 | ✓ SST/RCPT/0291 |
| date | 2026-12-08 | ✓ 2026-12-08 | ✓ 2026-12-08 |
| seller_name | Sunrise Stationery Traders (SAMPLE) | ✓ Sunrise Stationery Traders (SAMPLE) | ✓ Sunrise Stationery Traders (SAMPLE) |
| buyer_name | Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd |
| total | 18366.0 | ✓ 18366.0 | ✓ 18366.0 |
| currency | INR | ✓ INR | ✓ INR |
| country: country | IN | ✓ IN | ✓ IN |
| seller_tax_id | 27AAKFS9876Q1ZT | ✓ 27AAKFS9876Q1ZT | ✓ 27AAKFS9876Q1ZT |
| buyer_tax_id | 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 |

L1 proposed, seller_tax_id `27AAKFS9876Q1ZT`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `27AABCD1234E1Z8`: format OK, checksum OK, official registration not checked.

### india/sample-purchase-invoice.pdf

digital_pdf; 0.03 s; must-read 3/3.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | SST/2026-27/0418 | ✓ SST/2026-27/0418 | ✓ SST/2026-27/0418 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2026-12-20 | ✓ 2026-12-20 | ✓ 2026-12-20 |
| seller_name | Sunrise Stationery Traders (SAMPLE) | ✓ Sunrise Stationery Traders (SAMPLE) | ✓ Sunrise Stationery Traders (SAMPLE) |
| buyer_name | Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd |
| subtotal | 16200.0 | ✓ 16200.0 | ✓ 16200.0 |
| total | 18366.0 | ✓ 18366.0 | ✓ 18366.0 |
| currency | INR | ✓ INR | ✓ INR |
| country: country | IN | ✓ IN | ✓ IN |
| tax lines: 1. CGST | 1083.0 | ✓ 1083.0 | ✓ 1083.0 |
| tax lines: 2. SGST | 1083.0 | ✓ 1083.0 | ✓ 1083.0 |
| seller_tax_id | 27AAKFS9876Q1ZT | ✓ 27AAKFS9876Q1ZT | ✓ 27AAKFS9876Q1ZT |
| buyer_tax_id | 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 |
| line items: count | 3 | ✓ 3 | ✓ 3 |

L1 proposed, seller_tax_id `27AAKFS9876Q1ZT`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `27AABCD1234E1Z8`: format OK, checksum OK, official registration not checked.

### india/sample-sales-invoice.pdf

digital_pdf; 0.03 s; must-read 3/3.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | DLP/INV/2026/1107 | ✓ DLP/INV/2026/1107 | ✓ DLP/INV/2026/1107 |
| date | 2026-12-01 | ✓ 2026-12-01 | ✓ 2026-12-01 |
| seller_name | Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd |
| buyer_name | Bluewave Retail LLP (SAMPLE) | ✓ Bluewave Retail LLP (SAMPLE) | ✓ Bluewave Retail LLP (SAMPLE) |
| subtotal | 23000.0 | ✓ 23000.0 | ✓ 23000.0 |
| total | 27140.0 | ✓ 27140.0 | ✓ 27140.0 |
| currency | INR | ✓ INR | ✓ INR |
| country: country | IN | ✓ IN | ✓ IN |
| tax lines: 1. IGST | 4140.0 | ✓ 4140.0 | ✓ 4140.0 |
| seller_tax_id | 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 |
| buyer_tax_id | 29AAQFB4321K1Z6 | ✓ 29AAQFB4321K1Z6 | ✓ 29AAQFB4321K1Z6 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `27AABCD1234E1Z8`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `29AAQFB4321K1Z6`: format OK, checksum OK, official registration not checked.

### india/sample-scanned-invoice-digital.pdf

digital_pdf; 0.04 s; must-read 3/3.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | GPH-2026-0733 | ✓ GPH-2026-0733 | ✓ GPH-2026-0733 |
| date | 2026-12-03 | ✓ 2026-12-03 | ✓ 2026-12-03 |
| seller_name | Greenleaf Print House (SAMPLE) | ✓ Greenleaf Print House (SAMPLE) | ✓ Greenleaf Print House (SAMPLE) |
| buyer_name | Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd |
| subtotal | 5150.0 | ✓ 5150.0 | ✓ 5150.0 |
| total | 6077.0 | ✓ 6077.0 | ✓ 6077.0 |
| currency | INR | ✓ INR | ✓ INR |
| country: country | IN | ✓ IN | ✓ IN |
| tax lines: 1. CGST | 463.5 | ✓ 463.5 | ✓ 463.5 |
| tax lines: 2. SGST | 463.5 | ✓ 463.5 | ✓ 463.5 |
| seller_tax_id | 27AAGFG5555P1ZR | ✓ 27AAGFG5555P1ZR | ✓ 27AAGFG5555P1ZR |
| buyer_tax_id | 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `27AAGFG5555P1ZR`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `27AABCD1234E1Z8`: format OK, checksum OK, official registration not checked.

### india/sample-scanned-invoice.jpg

scan_jpg; 3.24 s; characters 98.7%, words 99.1%; must-read 3/3.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | GPH-2026-0733 | ✓ GPH-2026-0733 | ✓ GPH-2026-0733 |
| date | 2026-12-03 | ✓ 2026-12-03 | ✓ 2026-12-03 |
| seller_name | Greenleaf Print House (SAMPLE) | ✓ Greenleaf Print House (SAMPLE) | ✓ Greenleaf Print House (SAMPLE) |
| buyer_name | Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd |
| subtotal | 5150.0 | ✓ 5150.0 | ✓ 5150.0 |
| total | 6077.0 | ✓ 6077.0 | ✓ 6077.0 |
| currency | INR | ✓ INR | ✓ INR |
| country: country | IN | ✓ IN | ✓ IN |
| tax lines: 1. CGST | 463.5 | ✓ 463.5 | ✓ 463.5 |
| tax lines: 2. SGST | 463.5 | ✓ 463.5 | ✓ 463.5 |
| seller_tax_id | 27AAGFG5555P1ZR | ✓ 27AAGFG5555P1ZR | ✓ 27AAGFG5555P1ZR |
| buyer_tax_id | 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `27AAGFG5555P1ZR`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `27AABCD1234E1Z8`: format OK, checksum OK, official registration not checked.

### india/sample-scanned-invoice.pdf

scan_pdf; 3.27 s; characters 98.7%, words 99.1%; must-read 3/3.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | GPH-2026-0733 | ✓ GPH-2026-0733 | ✓ GPH-2026-0733 |
| date | 2026-12-03 | ✓ 2026-12-03 | ✓ 2026-12-03 |
| seller_name | Greenleaf Print House (SAMPLE) | ✓ Greenleaf Print House (SAMPLE) | ✓ Greenleaf Print House (SAMPLE) |
| buyer_name | Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd | ✓ Demo Ledger Pvt Ltd |
| subtotal | 5150.0 | ✓ 5150.0 | ✓ 5150.0 |
| total | 6077.0 | ✓ 6077.0 | ✓ 6077.0 |
| currency | INR | ✓ INR | ✓ INR |
| country: country | IN | ✓ IN | ✓ IN |
| tax lines: 1. CGST | 463.5 | ✓ 463.5 | ✓ 463.5 |
| tax lines: 2. SGST | 463.5 | ✓ 463.5 | ✓ 463.5 |
| seller_tax_id | 27AAGFG5555P1ZR | ✓ 27AAGFG5555P1ZR | ✓ 27AAGFG5555P1ZR |
| buyer_tax_id | 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 | ✓ 27AABCD1234E1Z8 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `27AAGFG5555P1ZR`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `27AABCD1234E1Z8`: format OK, checksum OK, official registration not checked.

### uk/uk-invoice-2-photo.jpg (held-out)

photo_jpg; 2.79 s; characters 98.1%, words 99.0%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | PPW/2026/118 | ✓ PPW/2026/118 | ✓ PPW/2026/118 |
| date | 2026-11-28 | ✓ 2026-11-28 | ✗ - *(rules)* |
| due_date | 2026-12-28 | ✓ 2026-12-28 | ✓ 2026-12-28 |
| seller_name | Pennine Print Works Ltd (SAMPLE) | ✓ Pennine Print Works Ltd (SAMPLE) | ✓ Pennine Print Works Ltd (SAMPLE) |
| buyer_name | Moorside Events Ltd (SAMPLE) | ✓ Moorside Events Ltd (SAMPLE) | ✓ Moorside Events Ltd (SAMPLE) |
| subtotal | 470.3 | ✓ 470.3 | ✗ - *(rules)* |
| total | 564.36 | ✓ 564.36 | ✓ 564.36 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 94.06 | ✗ - *(rules)* | ✓ 94.06 |
| seller_tax_id | GB731624845 | ✗ - *(rules)* | ✓ GB731624845 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `GB731624845`: format OK, checksum OK, official registration not checked.

### uk/uk-invoice-2-scan.jpg (held-out)

scan_jpg; 2.99 s; characters 98.3%, words 96.9%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | PPW/2026/118 | ✓ PPW/2026/118 | ✓ PPW/2026/118 |
| date | 2026-11-28 | ✓ 2026-11-28 | ✗ - *(rules)* |
| due_date | 2026-12-28 | ✓ 2026-12-28 | ✓ 2026-12-28 |
| seller_name | Pennine Print Works Ltd (SAMPLE) | ✓ Pennine Print Works Ltd (SAMPLE) | ✓ Pennine Print Works Ltd (SAMPLE) |
| buyer_name | Moorside Events Ltd (SAMPLE) | ✓ Moorside Events Ltd (SAMPLE) | ✓ Moorside Events Ltd (SAMPLE) |
| subtotal | 470.3 | ✓ 470.3 | ✗ - *(rules)* |
| total | 564.36 | ✓ 564.36 | ✓ 564.36 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 94.06 | ✗ - *(rules)* | ✓ 94.06 |
| seller_tax_id | GB731624845 | ✗ - *(rules)* | ✓ GB731624845 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `GB731624845`: format OK, checksum OK, official registration not checked.

### uk/uk-invoice-2-scan.pdf (held-out)

scan_pdf; 2.87 s; characters 98.1%, words 96.9%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | PPW/2026/118 | ✓ PPW/2026/118 | ✓ PPW/2026/118 |
| date | 2026-11-28 | ✓ 2026-11-28 | ✗ - *(rules)* |
| due_date | 2026-12-28 | ✓ 2026-12-28 | ✓ 2026-12-28 |
| seller_name | Pennine Print Works Ltd (SAMPLE) | ✓ Pennine Print Works Ltd (SAMPLE) | ✓ Pennine Print Works Ltd (SAMPLE) |
| buyer_name | Moorside Events Ltd (SAMPLE) | ✓ Moorside Events Ltd (SAMPLE) | ✓ Moorside Events Ltd (SAMPLE) |
| subtotal | 470.3 | ✓ 470.3 | ✗ - *(rules)* |
| total | 564.36 | ✓ 564.36 | ✓ 564.36 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 94.06 | ✗ - *(rules)* | ✓ 94.06 |
| seller_tax_id | GB731624845 | ✗ - *(rules)* | ✓ GB731624845 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `GB731624845`: format OK, checksum OK, official registration not checked.

### uk/uk-invoice-2.pdf (held-out)

digital_pdf; 0.02 s; characters 100.0%, words 100.0%; must-read 5/5.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | PPW/2026/118 | ✓ PPW/2026/118 | ✓ PPW/2026/118 |
| date | 2026-11-28 | ✓ 2026-11-28 | ✗ - *(rules)* |
| due_date | 2026-12-28 | ✓ 2026-12-28 | ✓ 2026-12-28 |
| seller_name | Pennine Print Works Ltd (SAMPLE) | ✓ Pennine Print Works Ltd (SAMPLE) | ✓ Pennine Print Works Ltd (SAMPLE) |
| buyer_name | Moorside Events Ltd (SAMPLE) | ✓ Moorside Events Ltd (SAMPLE) | ✓ Moorside Events Ltd (SAMPLE) |
| subtotal | 470.3 | ✓ 470.3 | ✗ - *(rules)* |
| total | 564.36 | ✓ 564.36 | ✓ 564.36 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 94.06 | ✗ - *(rules)* | ✓ 94.06 |
| seller_tax_id | GB731624845 | ✗ - *(rules)* | ✓ GB731624845 |
| line items: count | 2 | ✓ 2 | ✓ 2 |

L1 proposed, seller_tax_id `GB731624845`: format OK, checksum OK, official registration not checked.

### uk/uk-invoice-5-scan.jpg (held-out)

scan_jpg; 3.32 s; characters 99.1%, words 98.2%; must-read 6/6.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | HD-5521 | ✓ HD-5521 | ✓ HD-5521 |
| date | 2026-12-02 | ✓ 2026-12-02 | ✓ 2026-12-02 |
| due_date | 2027-01-01 | ✓ 2027-01-01 | ✓ 2027-01-01 |
| seller_name | Harbourside Digital Ltd (SAMPLE) | ✓ Harbourside Digital Ltd (SAMPLE) | ✓ Harbourside Digital Ltd (SAMPLE) |
| buyer_name | Meadow Lane Nursery Ltd (SAMPLE) | ✓ Meadow Lane Nursery Ltd (SAMPLE) | ✓ Meadow Lane Nursery Ltd (SAMPLE) |
| subtotal | 520.0 | ✓ 520.0 | ✗ - *(rules)* |
| total | 606.0 | ✓ 606.0 | ✓ 606.0 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 80.0 | ✗ - *(rules)* | ✓ 80.0 |
| tax lines: 2. VAT 5% | 6.0 | ✗ - *(rules)* | ✓ 6.0 |
| seller_tax_id | GB441729352 | ✗ - *(rules)* | ✓ GB441729352 |
| buyer_tax_id | GB662015857 | ✗ - *(rules)* | ✓ GB662015857 |
| line items: count | 2 | ✓ 2 | ✗ 4 *(rules)* |

L1 proposed, seller_tax_id `GB441729352`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `GB662015857`: format OK, checksum OK, official registration not checked.

### uk/uk-invoice-5-scan.pdf (held-out)

scan_pdf; 3.02 s; characters 99.2%, words 99.1%; must-read 6/6.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | HD-5521 | ✓ HD-5521 | ✓ HD-5521 |
| date | 2026-12-02 | ✓ 2026-12-02 | ✓ 2026-12-02 |
| due_date | 2027-01-01 | ✓ 2027-01-01 | ✓ 2027-01-01 |
| seller_name | Harbourside Digital Ltd (SAMPLE) | ✓ Harbourside Digital Ltd (SAMPLE) | ✓ Harbourside Digital Ltd (SAMPLE) |
| buyer_name | Meadow Lane Nursery Ltd (SAMPLE) | ✓ Meadow Lane Nursery Ltd (SAMPLE) | ✓ Meadow Lane Nursery Ltd (SAMPLE) |
| subtotal | 520.0 | ✓ 520.0 | ✗ - *(rules)* |
| total | 606.0 | ✓ 606.0 | ✓ 606.0 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 80.0 | ✗ - *(rules)* | ✓ 80.0 |
| tax lines: 2. VAT 5% | 6.0 | ✗ - *(rules)* | ✓ 6.0 |
| seller_tax_id | GB441729352 | ✗ - *(rules)* | ✓ GB441729352 |
| buyer_tax_id | GB662015857 | ✗ - *(rules)* | ✓ GB662015857 |
| line items: count | 2 | ✓ 2 | ✗ 4 *(rules)* |

L1 proposed, seller_tax_id `GB441729352`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `GB662015857`: format OK, checksum OK, official registration not checked.

### uk/uk-invoice-5.pdf (held-out)

digital_pdf; 0.03 s; characters 100.0%, words 100.0%; must-read 6/6.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | HD-5521 | ✓ HD-5521 | ✓ HD-5521 |
| date | 2026-12-02 | ✓ 2026-12-02 | ✓ 2026-12-02 |
| due_date | 2027-01-01 | ✓ 2027-01-01 | ✓ 2027-01-01 |
| seller_name | Harbourside Digital Ltd (SAMPLE) | ✓ Harbourside Digital Ltd (SAMPLE) | ✓ Harbourside Digital Ltd (SAMPLE) |
| buyer_name | Meadow Lane Nursery Ltd (SAMPLE) | ✓ Meadow Lane Nursery Ltd (SAMPLE) | ✓ Meadow Lane Nursery Ltd (SAMPLE) |
| subtotal | 520.0 | ✓ 520.0 | ✗ - *(rules)* |
| total | 606.0 | ✓ 606.0 | ✓ 606.0 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 80.0 | ✗ - *(rules)* | ✓ 80.0 |
| tax lines: 2. VAT 5% | 6.0 | ✗ - *(rules)* | ✓ 6.0 |
| seller_tax_id | GB441729352 | ✗ - *(rules)* | ✓ GB441729352 |
| buyer_tax_id | GB662015857 | ✗ - *(rules)* | ✓ GB662015857 |
| line items: count | 2 | ✓ 2 | ✗ 4 *(rules)* |

L1 proposed, seller_tax_id `GB441729352`: format OK, checksum OK, official registration not checked.

L1 proposed, buyer_tax_id `GB662015857`: format OK, checksum OK, official registration not checked.

### uk/uk-vat-invoice-photo.jpg

photo_jpg; 3.62 s; characters 99.1%, words 100.0%; must-read 7/7.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | TOS-58213 | ✓ TOS-58213 | ✓ TOS-58213 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Thistle & Oak Supplies Ltd (SAMPLE) | ✓ Thistle & Oak Supplies Ltd (SAMPLE) | ✓ Thistle & Oak Supplies Ltd (SAMPLE) |
| buyer_name | Harbourview Consulting Ltd (SAMPLE) | ✓ Harbourview Consulting Ltd (SAMPLE) | ✓ Harbourview Consulting Ltd (SAMPLE) |
| subtotal | 473.0 | ✓ 473.0 | ✓ 473.0 |
| total | 554.85 | ✓ 554.85 | ✓ 554.85 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 77.6 | ✗ - *(rules)* | ✓ 77.6 |
| tax lines: 2. VAT 5% | 4.25 | ✗ - *(rules)* | ✓ 4.25 |
| seller_tax_id | GB482917318 | ✗ - *(rules)* | ✓ GB482917318 |
| line items: count | 3 | ✓ 3 | ✓ 3 |

L1 proposed, seller_tax_id `GB482917318`: format OK, checksum OK, official registration not checked.

### uk/uk-vat-invoice-scan.jpg

scan_jpg; 3.88 s; characters 99.1%, words 98.4%; must-read 7/7.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | TOS-58213 | ✓ TOS-58213 | ✓ TOS-58213 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Thistle & Oak Supplies Ltd (SAMPLE) | ✓ Thistle & Oak Supplies Ltd (SAMPLE) | ✓ Thistle & Oak Supplies Ltd (SAMPLE) |
| buyer_name | Harbourview Consulting Ltd (SAMPLE) | ✓ Harbourview Consulting Ltd (SAMPLE) | ✓ Harbourview Consulting Ltd (SAMPLE) |
| subtotal | 473.0 | ✓ 473.0 | ✓ 473.0 |
| total | 554.85 | ✓ 554.85 | ✓ 554.85 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 77.6 | ✗ - *(rules)* | ✓ 77.6 |
| tax lines: 2. VAT 5% | 4.25 | ✗ - *(rules)* | ✓ 4.25 |
| seller_tax_id | GB482917318 | ✗ - *(rules)* | ✓ GB482917318 |
| line items: count | 3 | ✓ 3 | ✓ 3 |

L1 proposed, seller_tax_id `GB482917318`: format OK, checksum OK, official registration not checked.

### uk/uk-vat-invoice-scan.pdf

scan_pdf; 3.9 s; characters 98.2%, words 97.6%; must-read 7/7.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | TOS-58213 | ✓ TOS-58213 | ✓ TOS-58213 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Thistle & Oak Supplies Ltd (SAMPLE) | ✓ Thistle & Oak Supplies Ltd (SAMPLE) | ✓ Thistle & Oak Supplies Ltd (SAMPLE) |
| buyer_name | Harbourview Consulting Ltd (SAMPLE) | ✓ Harbourview Consulting Ltd (SAMPLE). | ✓ Harbourview Consulting Ltd (SAMPLE). |
| subtotal | 473.0 | ✓ 473.0 | ✓ 473.0 |
| total | 554.85 | ✓ 554.85 | ✓ 554.85 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 77.6 | ✗ - *(rules)* | ✓ 77.6 |
| tax lines: 2. VAT 5% | 4.25 | ✗ - *(rules)* | ✓ 4.25 |
| seller_tax_id | GB482917318 | ✗ - *(rules)* | ✓ GB482917318 |
| line items: count | 3 | ✓ 3 | ✓ 3 |

L1 proposed, seller_tax_id `GB482917318`: format OK, checksum OK, official registration not checked.

### uk/uk-vat-invoice.pdf

digital_pdf; 0.03 s; characters 100.0%, words 100.0%; must-read 7/7.

| Item | Expected | App | L1 proposed |
|---|---|---|---|
| number | TOS-58213 | ✓ TOS-58213 | ✓ TOS-58213 |
| date | 2026-12-05 | ✓ 2026-12-05 | ✓ 2026-12-05 |
| due_date | 2027-01-04 | ✓ 2027-01-04 | ✓ 2027-01-04 |
| seller_name | Thistle & Oak Supplies Ltd (SAMPLE) | ✓ Thistle & Oak Supplies Ltd (SAMPLE) | ✓ Thistle & Oak Supplies Ltd (SAMPLE) |
| buyer_name | Harbourview Consulting Ltd (SAMPLE) | ✓ Harbourview Consulting Ltd (SAMPLE) | ✓ Harbourview Consulting Ltd (SAMPLE) |
| subtotal | 473.0 | ✓ 473.0 | ✓ 473.0 |
| total | 554.85 | ✓ 554.85 | ✓ 554.85 |
| currency | GBP | ✓ GBP | ✓ GBP |
| country: country | GB | ✓ GB | ✓ GB |
| tax lines: 1. VAT 20% | 77.6 | ✗ - *(rules)* | ✓ 77.6 |
| tax lines: 2. VAT 5% | 4.25 | ✗ - *(rules)* | ✓ 4.25 |
| seller_tax_id | GB482917318 | ✗ - *(rules)* | ✓ GB482917318 |
| line items: count | 3 | ✓ 3 | ✓ 3 |

L1 proposed, seller_tax_id `GB482917318`: format OK, checksum OK, official registration not checked.
