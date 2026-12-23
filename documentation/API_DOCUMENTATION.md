# API documentation

Live, always-current docs: **http://localhost:8000/api/docs/** (Swagger UI) and `/api/schema/` (OpenAPI 3).

Base path `/api/v1/`. JSON only. Auth is by httpOnly cookies set at login; API clients such as
Swagger may instead send `Authorization: Bearer <access token>`.

Every unsafe request (POST, PATCH, DELETE) made with cookies must send the `X-CSRFToken` header,
equal to the `csrftoken` cookie. Call `GET /auth/csrf/` once to receive that cookie.

## Implemented endpoints (Milestone 1)

| Method | Path | Auth | Body | Success |
| --- | --- | --- | --- | --- |
| GET | `/auth/csrf/` | none | | 200, sets `csrftoken` cookie |
| POST | `/auth/register/` | none | `full_name, email, password, password_confirm` | 201 user + auth cookies |
| POST | `/auth/login/` | none | `email, password` | 200 user + auth cookies |
| POST | `/auth/logout/` | none | | 204, cookies cleared, refresh token blacklisted |
| POST | `/auth/token/refresh/` | refresh cookie | | 200, new rotated cookies |
| GET | `/auth/me/` | yes | | 200 `{id, full_name, email, created_at}` |
| PATCH | `/auth/me/` | yes | `full_name` | 200 user |
| POST | `/auth/password/change/` | yes | `current_password, new_password` | 204 |
| POST | `/auth/password/reset/` | none | `email` | 202 (same answer whether or not the email exists) |
| POST | `/auth/password/reset/confirm/` | none | `uid, token, new_password` | 204 |

Cookies: `m2l_access` (15 min), `m2l_refresh` (7 days, path `/api/v1/auth/`, rotated on use),
`m2l_session` (marker for the route guard). All httpOnly, SameSite=Lax, Secure in production.

## Errors

```json
{"error": {"code": "validation_error", "message": "Passwords do not match.", "details": {"password_confirm": ["Passwords do not match."]}}}
```

| Status | When |
| --- | --- |
| 400 | Validation failed (`details` holds field errors) |
| 401 | Not logged in or session expired |
| 403 | CSRF check failed |
| 404 | Not found (also used for other users' resources) |
| 429 | Rate limited (`details.retry_after_seconds`) |

Rate limits: login 5/min per IP and per email, register 3/min per IP, password reset 3/hour per IP.

## Email connections (Milestones 3 and 4)

| Method | Path | Success | Notes |
| --- | --- | --- | --- |
| POST | `/email-connections/gmail/connect/` | 200 `{authorization_url}` | Body `{connection_id?}` to reauthorize. 503 `provider_not_configured` if Google keys or encryption key are missing. 20/hour per user |
| GET | `/email-connections/gmail/callback/` | 302 to `FRONTEND_URL/email-connections?result=...` | Called by Google, not by the frontend |
| GET | `/email-connections/` | 200 paginated list | `?include=disconnected` to include disconnected rows |
| GET | `/email-connections/{id}/` | 200 connection | |
| GET | `/email-connections/{id}/status/` | 200 `{status, status_label, checked_at, last_error}` | Refreshes the access token if it is about to expire |
| POST | `/email-connections/{id}/refresh/` | 200 connection | Forces a refresh. 409 `access_revoked` / `authorization_required` when the user must reconnect |
| DELETE | `/email-connections/{id}/` | 204 | Revokes at Google (unless another user shares that Google account), wipes tokens, status `disconnected` |
| GET | `/email-connections/summary/` | 200 `{total, active, failed, recent_events[]}` | Dashboard numbers |

Callback `result` values: `connected`, `reconnected`, `already_connected`, `denied`,
`scope_missing`, `account_mismatch`, `invalid_state`, `failed`.

Connection object (no token fields exist):

```json
{"id": "uuid", "provider": "gmail", "provider_label": "Gmail", "email_address": "owner@gmail.com",
 "status": "connected", "status_label": "Connected", "granted_scopes": ["openid", "..."],
 "missing_scopes": [], "needs_reconnect": false, "connected_at": "...", "last_successful_sync": "...",
 "last_error": ""}
```

Another user's connection id always answers 404.

## Gmail messages (Milestone 6)

`GET /email-connections/{id}/messages/?page_size=20&page_token=...&q=...`

| Param | Rule |
| --- | --- |
| `page_size` | 1 to 25, default 20 |
| `page_token` | `next_page_token` from the previous page (Gmail cursor) |
| `q` | Gmail search text, max 300 chars (e.g. `invoice from:vendor@example.com`) |

200 response:

```json
{"results": [{"message_id": "...", "thread_id": "...", "sender": "Vendor <v@example.com>", "to": "owner@gmail.com",
  "subject": "Invoice 42", "received_at": "2026-12-08T05:00:00Z", "snippet": "Please find attached", "is_unread": true,
  "has_attachments": true}],
 "next_page_token": "..." , "result_size_estimate": 40}
```

Errors: 409 `authorization_required` (Gmail permission missing: reconnect), 409 `access_revoked`,
409 `disconnected`, 429 `gmail_rate_limited`, 502 `gmail_unavailable`. Limit: 60 requests/min per user.
Only headers and Google's snippet are fetched (`format=metadata`); bodies and attachments are never
downloaded, and nothing is stored.


## Documents (D1)

All under `/api/v1/documents/`. Login required; every id belongs to the caller (others answer 404).

### Choose what to import

`GET /documents/email-message/?connection_id=<uuid>&message_id=<gmail id>` reads ONE email from Gmail
(`format=full`, read-only) and lists its parts. Nothing is downloaded or stored.

```json
{"message_id": "18c...", "sender": "Vendor <billing@vendor.example>", "subject": "Invoice 77",
 "received_at": "2026-12-08T05:00:00Z",
 "attachments": [{"part_id": "2", "filename": "INV-77.pdf", "mime_type": "application/pdf", "size": 48211,
                  "supported": true, "reason": "", "imported": false}],
 "body": {"available": true, "mime_type": "text/html", "imported": false}}
```

`supported` is false for anything other than PDF, JPG, PNG, TIFF or WEBP, or for files over
`DOCUMENT_MAX_FILE_MB` (default 20); `reason` says why.

### Import

`POST /documents/import/` (CSRF header required)

```json
{"connection_id": "uuid", "message_id": "18c...", "part_ids": ["2", "3"], "include_body": false}
```

The message is fetched again (names and sizes from the browser are never trusted), only the listed
parts are downloaded, each file's real type is checked from its bytes (a `.pdf` that is not a PDF is
skipped), and files are stored encrypted. A file with the same SHA-256 as one the user already has is
not stored again.

```json
{"imported": 1, "duplicates": 1, "skipped": 0,
 "items": [{"part_id": "2", "filename": "INV-77.pdf", "result": "imported", "reason": "", "document_id": "uuid"},
           {"part_id": "3", "filename": "copy.pdf", "result": "duplicate", "reason": "You already imported this file.",
            "document_id": "uuid"}]}
```

Limits: 20 parts per call, 30 imports/min per user. Errors as for Gmail messages (409 reconnect, 429, 502).

### List, download, delete

- `GET /documents/?page=1&status=waiting&kind=pdf` paginated list (`status`: waiting, reading,
  needs_review, approved, failed; `kind`: pdf, image, email_body).
- `GET /documents/{id}/` one document.
- `GET /documents/{id}/file/` the original file, decrypted, always as a download
  (`Content-Disposition: attachment`, `nosniff`, sandbox CSP).
- `DELETE /documents/{id}/` removes the document, its encrypted file, and the email record if it has no other files.

### Reading (D2)

- Document `status`: waiting, reading, text_ready, needs_review, approved, failed. New fields:
  `text_method` (pdf_text, email_text, ocr_needed, ocr), `text_method_label`, `note` (a hint such as
  "Scanned document: reading it with OCR comes in the next update").
- `GET /documents/{id}/text/` pages read so far:
  `[{"page_number": 1, "method": "pdf_text", "method_label": "Text from the PDF", "width": 595, "height": 842,
  "text": "...", "words": [{"t": "Invoice", "b": [0.08, 0.06, 0.16, 0.07], "c": 1.0}]}]`.
  Boxes are fractions (0 to 1) of the page width and height, from the top-left corner.
- `GET /documents/{id}/pages/{n}/image/` page n as PNG (longest side up to 1600 px). 404 for email text.
- `POST /documents/{id}/retry/` read a document again ("Read again"): allowed when it failed, or has been on Waiting/Reading for 2+ minutes (`can_retry`); otherwise 409 `cannot_retry`.
- `GET /documents/{id}/extraction/` invoice values found (`data`, `machine_data`, `warnings`, `edited`, `approved_at`); 404 `not_ready` before extraction.
- `PUT /documents/{id}/extraction/` body `{"data": {...}, "approve": true|false}` saves corrections; 409 `not_reviewable` while it is read again.
- `POST /documents/approve/` body `{"ids": [...]}` approves the chosen documents that have no warnings.
- `GET /documents/export/?file=xlsx|csv&table=documents|items|taxes&only_approved=true&document_type=...` downloads the values (20/min). Excel has the sheets Documents, Line items and Tax lines (L6); CSV gives one of them.
- `GET /documents/dashboard/?month=YYYY-MM` month totals (purchases, sales, gst_paid, gst_collected, net_gst, receipts), counts, status counts, top vendors / customers, last 6 months.
- `GET|PUT /documents/auto-import/` `{enabled, days_back (1-365)}` plus read-only `last_run_at`, `last_result`.
- `POST /documents/auto-import/run/` find invoice emails now (up to 25 new emails; 6/min). Returns `{checked, imported, duplicates, skipped, error}`.
- `GET /documents/{id}/extraction/` also returns `confidence` (OCR confidence 0-1 per value; empty for exact text).
- L3: `GET /documents/{id}/extraction/` also returns `uncertain` (field -> why it is marked yellow),
  `originals` (field -> printed label and value), `language`, `country` ("" = not sure),
  `country_confidence`, `country_reasons`, `country_by_user` and `country_choices`.
- L3: `PUT /documents/{id}/country/` body `{"country": "DE"}` (or `""` for not sure) sets the country and
  reads the values again with its number / date rules (your corrections are kept). 400 for an unknown
  code, 404 for another user's document, 409 while the document is being read.
- L3: document list / detail also return `language`, `country`, `country_confidence`, `country_by_user`.
- L3: `POST /documents/approve/` skips documents with yellow marks (`uncertain`).
- L4: `data` / `machine_data` also have `tax_lines` (list of `{type, label, rate, base, amount, included}`),
  `seller_tax_id`, `buyer_tax_id`. When `PUT` sends `tax_lines`, they win and the CGST / SGST / IGST /
  Cess values are recalculated from them; without `tax_lines` the old values are used.
- L4: `GET /documents/{id}/extraction/` also returns `tax_ids` (`{"seller": {value, type, name, country,
  format, checksum, official: "not_checked"}, "buyer": ...}`), `tax_types` (`[{code, name}]` from
  `rules/taxes.json`) and `duplicate_of` (`{id, filename, status}` or null).
- L4: the document list `summary` has `duplicate` (true/false). `POST /documents/approve/` never
  approves a possible duplicate (it always has a warning).
- L5: `GET /documents/{id}/extraction/` also returns `translation`: null unless the document language
  is German; otherwise `{available, reason, engine, texts: {original description: English},
  numbers_differ: [original descriptions whose digits changed]}`. Translations are display-only: `PUT`
  ignores them and they never change `data`.

### OCR (D3)

- `text_method` `ocr_needed` means the worker found no text and queued OCR; `ocr` means the text came from OCR.
- Pages from `GET /documents/{id}/text/` now include `mean_confidence` (0 to 1, null when there are no
  words). OCR words carry their own confidence in `c`; text from a PDF always has `c = 1`.

### Layout (D4)

Each page from `GET /documents/{id}/text/` has `layout`:

```json
{"version": 1,
 "lines": [{"text": "Invoice No: SST-0418", "box": [x0, y0, x1, y1], "words": [3, 4, 5], "segments": ["Invoice No:", "SST-0418"]}],
 "blocks": [{"kind": "text", "box": [...], "text": "Sunrise Stationery Traders\n12 Example Market Road"}],
 "fields": [{"key": "Invoice No", "value": "SST-0418", "label": "invoice no", "row": 2, "key_box": [...], "value_box": [...]}],
 "tables": [{"box": [...], "header": ["#", "Description", "Qty"], "header_labels": ["#", "description", "qty"],
             "column_centres": [...], "rows": [["1", "A4 Copier Paper", "10"]]}],
 "ignored": [99]}
```

Boxes are page fractions; they are `null` for email text. `ignored` lists word indexes left out (watermarks).
