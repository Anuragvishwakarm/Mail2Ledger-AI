# Tax ID validation methods (L1)

Every tax ID check has **three separate levels**. They are never mixed together:

| Level | What it proves | Done by Mail2Ledger? |
|---|---|---|
| 1. Format | Right length, right letters/digits in the right places | Yes (offline) |
| 2. Checksum | The check digit matches the other digits, so a typing or OCR mistake is likely caught | Yes (offline), only for countries that have a check digit |
| 3. Official registration | The number is really issued and active in the government register | **No. Not implemented.** |

Level 3 would send the tax ID to a government website. Mail2Ledger keeps all processing
offline, so it is not done. The app must show this clearly, for example:
**"Format OK · Check digit OK · Not verified with the tax office"**.
A correct check digit does **not** prove that a business is registered.

Each country has its own rules. No rule is shared between countries.

Reference code: `evaluation/taxid_checks.py` (plain Python, no extra packages).
It was cross-checked against the open-source library python-stdnum 2.2 on
30,000 random numbers per type, with the same result every time.

---

## 1. India – GSTIN (15 characters)

Example layout: `27 AAKFS9876Q 1 Z T`

| Position | Meaning | Format rule |
|---|---|---|
| 1–2 | State / UT code | 01–38, or 96, 97, 99 |
| 3–12 | PAN of the business | 5 letters, 4 digits, 1 letter. 4th PAN letter = holder type (A, B, C, F, G, H, J, K, L, P, T). Digits not 0000 |
| 13 | Entity number for the same PAN in the same state | 1–9 or A–Z (not 0) |
| 14 | Fixed letter | Always `Z` |
| 15 | Check character | 0–9 or A–Z |

**Checksum: Luhn mod 36.**
1. Use the alphabet `0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ` (0 = 0 … Z = 35).
2. For the first 14 characters, from the left: multiply by 1, 2, 1, 2, …
3. For each product, add `product ÷ 36` (whole part) + `product mod 36`.
4. Check = `(36 − (sum mod 36)) mod 36`, turned back into a character.

Example: `27AAKFS9876Q1Z` → check character `T` → valid GSTIN `27AAKFS9876Q1ZT`.

**Official check (not implemented):** GST portal "Search Taxpayer" (services.gst.gov.in).

Note: the first Indian sample invoices used made-up GSTINs with a wrong check character
(for example `27AAKFS9876Q1Z2`). In the L1 rework they were replaced with made-up test values
that pass format and checksum (for example `27AAKFS9876Q1ZT`). They are still not registered.

## 2. Germany – Umsatzsteuer-Identifikationsnummer (USt-IdNr.)

**Format:** `DE` + 9 digits. The first digit is not 0. Example: `DE815472932`.
Spaces, dots and dashes are removed before checking.

**Checksum: ISO 7064 Mod 11,10** (over the first 8 digits; the 9th digit is the check digit).
1. Start with `product = 10`.
2. For each of the 8 digits: `sum = (digit + product) mod 10`; if `sum = 0` use 10.
   Then `product = (2 × sum) mod 11`.
3. Check digit = `11 − product`; if that is 10, the check digit is 0.

Example `DE815472932`: digits 8,1,5,4,7,2,9,3 end with product 9 → check = 11 − 9 = **2** ✓.

Not the same as the German tax number (Steuernummer), which has different formats per state
and is not checked.

**Official check (not implemented):** EU VIES (ec.europa.eu/taxation_customs/vies) or the
BZSt confirmation service (Bundeszentralamt für Steuern).

## 3. United Kingdom – VAT registration number

**Format:** `GB` + one of:
- 9 digits (normal), e.g. `GB482917318`
- 12 digits (9 digits + 3-digit branch number; the branch part is not checked)
- `GD` + 3 digits below 500 (government department) or `HA` + 3 digits 500 or more (health
  authority). These have no check digit.

**Checksum: weighted mod 97** (over the 9 digits).
1. Multiply the digits by the weights 8, 7, 6, 5, 4, 3, 2, 10, 1 and add them up.
2. Take the total mod 97.
3. Valid if the result is **0** (older numbers) or **42** (newer "+55" numbers; 55 is also
   accepted, like python-stdnum). Numbers whose first 3 digits are below 100 must give 0.

Example `GB482917318`: 32+56+12+45+4+21+6+10+8 = 194; 194 mod 97 = **0** ✓.

**Official check (not implemented):** HMRC "Check a UK VAT number" service (gov.uk).

## 4. Canada – Business Number (BN) with GST/HST program account

**Format:** 9 digits (BN9), optionally followed by a 2-letter program type and a 4-digit
reference (BN15). For GST/HST it is `RT`, e.g. `718452931RT0001`.
Other program types: RC (income tax), RP (payroll), RM (import/export), RZ, RR, RG, SL.

**Checksum: Luhn (mod 10)** over the 9 BN digits only. The program part has no check digit.
1. From the right, double every second digit; if the result is above 9, subtract 9.
2. Add all digits. Valid if the total ends in 0.

Example `718452931`: 7+2+8+8+5+4+9+6+1 = 50 → ends in 0 ✓.

Quebec QST numbers (e.g. `1234567890TQ0001`) are a separate number issued by Revenu Québec.
They are not checked in L1 (planned for later).

**Official check (not implemented):** CRA "GST/HST Registry" (canada.ca). It needs the
business name and the transaction date as well.

## 5. France – numéro de TVA intracommunautaire (OCR test only)

French is only used to test OCR in L1, but the sample ID is still real-format.
**Format:** `FR` + 2-digit key + 9-digit SIREN, e.g. `FR44732829320`.
**Checksum:** key = `(12 + 3 × (SIREN mod 97)) mod 97`, and the SIREN has its own Luhn check
(except Monaco numbers that start with 000). Newer keys with letters are not handled.
**Official check (not implemented):** EU VIES.

---

## What L1 does with this

- All made-up tax IDs in the sample invoices (including India) pass format and checksum (proved by
  `evaluation/tests/test_answer_key.py`).
- The evaluation report shows, for each sample, whether the tax ID was read correctly and
  whether the read value passes format and checksum. It always shows
  "official: not checked".
- The app itself is **not** changed in L1. These rules go into the app in a later milestone,
  only after approval.

## L4: in the app

- The checks are now in the app: `backend/apps/documents/tax_ids.py` (plain Python, offline).
- Added for L4: **Austria** UID (`ATU` + 8 digits, Luhn-based check digit) and **Switzerland** UID
  (`CHE` + 9 digits, weights 5 4 3 2 7 6 5 4, mod 11; `MWST` / `TVA` / `IVA` suffix allowed).
- Compared with python-stdnum on 140,000 random numbers (20,000 per type, GSTIN included): no
  difference. python-stdnum is only a development tool here, not an app dependency.
- Official registration is still **not checked** and is shown as "official register not checked".
- Note: the L3 Austrian sample (`at-rechnung-3`) has a wrong check digit by mistake (the generator gave
  python-stdnum the digits without the "U"). It is kept as a test: the app must warn about it.
