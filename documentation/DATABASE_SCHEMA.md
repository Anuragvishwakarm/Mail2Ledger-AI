# Database schema

PostgreSQL 17. Migrations live in each app's `migrations/` folder.

## Implemented (Milestone 1)

### `accounts_user`

| Column | Type | Notes |
| --- | --- | --- |
| id | bigint PK | |
| full_name | varchar(150) | |
| email | varchar(254) UNIQUE | stored lower-case; used to log in |
| password | varchar(128) | Django PBKDF2 hash, never plaintext |
| is_active | boolean | |
| is_staff, is_superuser | boolean | Django admin only |
| last_login | timestamptz | |
| created_at, updated_at | timestamptz | |

SimpleJWT's `token_blacklist_outstandingtoken` and `token_blacklist_blacklistedtoken` tables track
refresh tokens so logout and rotation can revoke them.

## Implemented (Milestone 3)

### `email_connections_emailconnection`

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid PK | not guessable in URLs |
| user_id | FK accounts_user | CASCADE |
| provider | varchar(20) | `gmail` (Outlook later) |
| provider_account_id | varchar(255) | Google's stable `sub` |
| email_address | varchar(254) | display only; can change at Google |
| encrypted_access_token | text | Fernet ciphertext; empty when wiped |
| encrypted_refresh_token | text | Fernet ciphertext; empty when wiped |
| token_expiry | timestamptz | |
| granted_scopes | jsonb | list of scopes Google granted |
| connection_status | varchar(30) | connected, authorization_required, token_expired, access_revoked, connection_failed, disconnected |
| connected_at, last_successful_sync | timestamptz | |
| last_error | varchar(500) | user-safe message, never a token |
| created_at, updated_at | timestamptz | |

Constraint `uniq_connection_per_user_account` = UNIQUE (user_id, provider, provider_account_id).
Index on (user_id, connection_status). Disconnect keeps the row (tokens wiped) so history survives.

### `email_connections_oauthstate`

user_id FK, provider, `state_hash` (SHA-256, unique), `encrypted_code_verifier`, optional
`connection_id` (reauthorize), `expires_at` (10 minutes), created_at. Deleted when used.

### `email_connections_connectionevent`

Append-only audit: user_id, connection_id (SET NULL), event_type (connected, reconnected,
refresh_failed, revoked_detected, connect_failed, disconnected), email_address, detail,
ip_address, user_agent, created_at. Never stores tokens or email content.

Diagram and full field list: the architecture plan, section "Database design".


## Documents app (D1)

### `documents_emailmessage`

One email the user chose to read: user_id, connection_id (SET NULL), account_email,
provider_message_id, thread_id, sender, subject, received_at, created_at. No body text.
UNIQUE (user_id, connection_id, provider_message_id). Deleted when its last file is deleted.

### `documents_sourcefile`

One attachment or email text: user_id, email_message_id, part_id (Gmail part, stable; `body` for the
email text), kind (pdf, image, email_body), filename, mime_type (from the real bytes), size_bytes,
sha256, storage_path (`<user id>/<random>.bin` under `DOCUMENT_STORAGE_DIR`, Fernet-encrypted),
created_at. UNIQUE (user_id, sha256): the same file is never stored twice for a user. Deleting the
row deletes the file on disk.

### `documents_document`

The file as it is read: user_id, source_file_id (one to one), document_type (unknown,
purchase_invoice, sales_invoice, payment_receipt, other), status (waiting, reading, needs_review,
approved, failed), page_count, error_message, created_at, updated_at. Index on (user_id, status).

D2 adds `text_method` to documents_document and two tables:

### `documents_processingjob`

document_id, step (extract_text, ocr, layout; later extract_fields), status (queued, running, done,
failed), attempts, max_attempts (3), run_after, started_at, finished_at, duration_ms, worker,
error (user-safe), created_at. Index on (status, run_after).

### `documents_ocrresult`

One row per page: document_id, page_number, method, width, height, text, words (JSON list of
`{"t", "b": [x0, y0, x1, y1], "c"}`), layout (JSON, D4: lines, blocks, fields, tables), created_at. UNIQUE (document_id, page_number).

Coming in later milestones: Transaction and
TransactionLineItem (D5), ExcelExport (D6).

## L3: languages and countries (migration `documents.0011_multilingual_fields`, adds fields only)

- `documents_document`: `language` (varchar 8, "" = unknown; a hint only), `country` (varchar 2, "" = not
  sure), `country_confidence` (float, null), `country_reasons` (jsonb list of the evidence),
  `country_by_user` (bool, the user chose the country; reading again keeps it).
- `documents_extraction`: `uncertain` (jsonb, field -> why it is marked yellow), `originals` (jsonb,
  field -> `{"label", "value"}` as printed).
- Old rows get empty defaults; no data is changed or deleted. `python manage.py describe_documents`
  fills them once for documents read before L3.

## L4: possible duplicates (migration `documents.0012_duplicate_of`, adds one field only)

- `documents_extraction.duplicate_of_id` (uuid, null, FK to `documents_document`, ON DELETE SET NULL):
  an older document of the same user with the same seller, number and total. Only a flag.
- Tax lines, `seller_tax_id` and `buyer_tax_id` live inside the existing `data` / `machine_data` jsonb
  (extraction version 3). Old rows are not changed; they are shown with tax lines built from their
  CGST / SGST / IGST / Cess values.

## L5: translations (migration `documents.0013_translations`, adds one field only)

- `documents_extraction.translations` (jsonb, default `{}`): `{"engine", "language", "texts":
  {original description: English}}`. Display only; never copied into `data`, `machine_data` or Excel.
