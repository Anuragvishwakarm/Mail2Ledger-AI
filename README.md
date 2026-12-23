# Mail2Ledger AI

Secure email integration platform. **Phase 1 complete (Milestones 1 to 7).** See `documentation/PHASE1_COMPLETION_REPORT.md`.
**Document reading: milestones D1 to D6 done** (choose attachments; a background worker reads digital PDFs, email text, and scans or photos with OCR, finds labels, values and tables, then pulls out invoice and receipt values for you to check and approve; download everything as Excel or CSV from the Documents page). See `documentation/DOCUMENT_PIPELINE.md`.

Users can register, log in, reset their password and edit their profile. They can connect one or
more Gmail accounts with Google sign-in (OAuth 2.0), see each account's status, reconnect and
disconnect, and see a read-only, searchable, paginated preview of recent emails (Inbox Preview).
In Inbox Preview they can tick emails, choose PDF or image attachments (or the email text), and save
them to the Documents page. Files are stored encrypted in `backend\data\documents` and the same file is
never stored twice.

| Part | Tech | Folder |
| --- | --- | --- |
| Backend API | Python 3.12+, Django 5.2 LTS, Django REST Framework, SimpleJWT | `backend/` |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS, TanStack Query | `frontend/` |
| Database | PostgreSQL 17 (Docker) | `docker-compose.yml` |
| Docs | Architecture, API, security, roadmap | `documentation/` |

## Run it on Windows

**Quick start (after the first-time setup below):** double-click `start-all.bat` in the main folder
(in PowerShell: `.\start-all.bat`). It opens 3 windows (backend, worker, website) and then the app
in your browser. Close those 3 windows to stop.

### 1. Install once

- **Python 3.12 or newer**: https://www.python.org/downloads/ (tick "Add python.exe to PATH")
- **Node.js 22 LTS**: https://nodejs.org/
- **Docker Desktop**: https://www.docker.com/products/docker-desktop/ (runs PostgreSQL for you).
  If you prefer not to use Docker, install PostgreSQL 17 from https://www.postgresql.org/download/windows/
  and create a database `mail2ledger` owned by user `mail2ledger` with password `mail2ledger`.

### 2. Start the database

Open **PowerShell** in the `Mail2Ledger-AI` folder:

```powershell
docker compose up -d
```

### 3. Start the backend (PowerShell window 1)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements\dev.txt
copy .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Open `backend\.env` in a text editor and paste the printed value after `DJANGO_SECRET_KEY=`.
Also set `DATABASE_URL` to your own PostgreSQL login. **All settings live in `backend\.env`;
the code has no built-in values.** Check that nothing is missing:

```powershell
python check_env.py
```

Then:

```powershell
python manage.py migrate
python manage.py runserver
```

If PowerShell refuses to run `Activate.ps1`, run this once and try again:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

The API is now at http://localhost:8000 and the interactive API docs at **http://localhost:8000/api/docs/**.

### 4. Start the frontend (PowerShell window 2)

```powershell
cd frontend
npm install
npm run dev
```

The website reads `BACKEND_URL` from `backend\.env` (a `frontend\.env.local` is optional).
Open **http://localhost:3000**, create an account, and you land on the dashboard.

### 5. Start the worker (PowerShell window 3)

The worker reads imported documents in the background. Keep it open while you use the app.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python manage.py run_worker
```

Password-reset emails are printed in the backend window during development (no email server needed).

## Updating from an earlier zip

1. Stop the backend and frontend (Ctrl+C in both windows).
2. Unzip the new file and copy everything over your existing `Mail2Ledger-AI` folder.
   Your `backend\.env` is not in the zip, so it is kept.
3. Backend window: `cd backend`, `.\.venv\Scripts\Activate.ps1`, then
   `pip install -r requirements\dev.txt`, then `python check_env.py --add` (adds any new setting lines from
   `.env.example` to your `.env`; never your secrets), then `python manage.py migrate` and `python manage.py runserver`.
4. Frontend window: `cd frontend`, `npm install`, `npm run dev`.
5. Worker window (from D2): `cd backend`, `.\.venv\Scripts\Activate.ps1`, `python manage.py run_worker`.
   Or double-click `backend\start-worker.bat` (in PowerShell type `.\start-worker.bat`): it checks the setup first (`python manage.py worker_check`), then starts the worker.

## Auto-import, dashboard and values to check

- **Documents page, "Auto-import invoice emails":** press **Find invoices now** to import PDFs and scans
  from Gmail emails about invoices, bills and receipts (last 7 to 180 days). Switch it **On** to check
  every 15 minutes while the worker runs. Each email is checked once. Gmail stays read-only.
- **Dashboard:** this month's purchases, sales, GST paid and collected, GST to pay, top vendors and
  customers, and a 6-month chart. Pick another month at the top right.
- **Review form:** a yellow box at the top lists values to check first: missing number, date or total,
  and values the OCR was unsure about (below 85%). Those boxes are yellow too.

## Optional: English translation of German item descriptions (L5)

The app works without it. To turn it on (one time, about 175 MB, then fully offline):

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements\translation.txt
python manage.py download_translation_model
```

Restart the worker. German line items then show a grey "English (machine translation)" line under the
description. The original text always stays the value. To switch it off, set `TRANSLATION_ENABLED=False`
in `backend\.env` and restart.

## Connect Gmail (after the Google setup)

1. Follow `documentation/GOOGLE_OAUTH_SETUP.md` once.
2. Make a token encryption key: in the backend window run `python manage.py generate_encryption_key`
   and put the printed value in `backend\.env` as `TOKEN_ENCRYPTION_KEYS=...`. Keep a safe copy.
3. Restart the backend. Open http://localhost:3000/email-connections and press **Connect Gmail**.

## Turn on the Inbox Preview (Gmail read-only)

1. Google Cloud Console, Google Auth Platform, **Data Access**, **Add or remove scopes**: tick
   `.../auth/gmail.readonly` (filter for "gmail.readonly"), Update, Save.
2. In `backend\.env` set `GMAIL_READ_ENABLED=True` and restart the backend.
3. Email Connections page: each account shows **Allow Gmail access**. Press it and allow on Google's page.
4. Open **Inbox Preview**.

## Common problems

| You see | Fix |
| --- | --- |
| "Google sign-in is not set up yet" | Add `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` to `backend\.env`, restart the backend |
| "Token encryption is not set up yet" | Run `python manage.py generate_encryption_key`, put it in `TOKEN_ENCRYPTION_KEYS`, restart |
| Google says "Access blocked" or "app not verified" for a Gmail | Add that Gmail under Google Cloud > Audience > Test users |
| Documents stay "Waiting" with "Is run_worker running?" | Start the worker (window 3): `python manage.py run_worker` |
| A document stays on "Reading" and nothing happens | Close every old worker window, then start one worker again. When it starts it puts back unfinished jobs and fixes documents stuck on Reading. After 2 minutes you can also press **Read again** on the document |
| Not sure what is wrong with the worker | `python manage.py worker_check` shows the database, installed parts, OCR models and the job queue, with a fix for each problem |
| A scan stays "Reading" for a long time the first time | The OCR models (about 135 MB) are downloading. Run `python manage.py download_ocr_models` once to do it in advance |
| `No module named 'onnxtr'` or "OCR is not installed" | Backend window: `pip install -r requirements\dev.txt`, then restart the worker |
| `No module named 'pdfplumber'` | Backend window: `pip install -r requirements\dev.txt` |
| Documents page is missing or "relation documents_... does not exist" | Run `python manage.py migrate` in the backend window, then restart it |
| Inbox Preview says "Please allow Gmail read access" | Check `GMAIL_READ_ENABLED=True` is in `backend\.env`, then press **Allow Gmail access** |
| An account shows "Access revoked" | Google access was removed or expired (test-mode grants expire after 7 days). Press **Reconnect** |
| `redirect_uri_mismatch` from Google | The redirect URI in Google Cloud must be exactly `http://localhost:8000/api/v1/email-connections/gmail/callback/` |

## Run the tests

```powershell
# backend (window 1, with .venv active). Uses the same backend\.env: makes a test_<name>
# database next to yours and deletes it afterwards.
python check_env.py
pytest
ruff check .

# frontend (window 2)
npm run lint
npm run typecheck
npm test
```

## Mac / Linux

Same steps, using `python3 -m venv .venv`, `source .venv/bin/activate`, `cp` instead of `copy`, and
`requirements/dev.txt`.

## Security notes

- Never commit `backend/.env` or `frontend/.env.local` (already in `.gitignore`).
- Login tokens live in httpOnly cookies; the browser JavaScript never sees them.
- See `documentation/SECURITY.md`.
