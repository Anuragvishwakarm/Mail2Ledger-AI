# L3.1 fix: no built-in settings (everything from backend\.env)

Your rule: no hard-coded values. Every setting comes from `backend\.env`, also for the tests.

## 1. Files changed
| File | Change |
|---|---|
| `backend/config/settings/test.py` | No values at all now. Tests use `backend\.env` like the app (database, keys, Google client, folders). They make a `test_<your database>` database and delete it afterwards. |
| `backend/config/settings/base.py`, `dev.py`, `prod.py` | Every `default=` removed. A missing name stops Django with "Set the NAME environment variable". Folders may be relative (`data/documents` = inside `backend`). |
| `backend/.env.example` | Lists every setting (new lines: `LOG_LEVEL`, `CSRF_TRUSTED_ORIGINS`, `BACKEND_URL`, `JWT_SIGNING_KEY`, email lines, `DOCUMENT_STORAGE_DIR`, `OCR_MODEL_DIR`, `AUTO_IMPORT_EVERY_MINUTES`, `SECURE_SSL_REDIRECT`, `REDIS_URL`). |
| `backend/check_env.py` (new) | `python check_env.py` lists names missing or empty in `.env` (names only, never values). `--add` copies missing lines from `.env.example` (saves `.env.bak`; never copies secrets or `DATABASE_URL`). |
| `backend/start-backend.bat` | Runs `check_env.py` first; starts on the address in `BACKEND_URL`. |
| `start-all.bat`, `frontend/start-frontend.bat` | Open the address in `FRONTEND_URL` from `backend\.env`. |
| `frontend/next.config.ts`, `frontend/.env.example` | Website reads `BACKEND_URL` from `backend\.env` (or `frontend\.env.local` if you have one). No built-in address. |
| Tests: `test_oauth_flow.py`, `email_connections/tests/conftest.py`, `frontend/tests/proxy.test.ts` | Compare with the values from `.env` instead of fixed text. |
| `backend/apps/accounts/tests/test_env_config.py` (new) | 6 tests: no `default=`/`setdefault` in settings, every setting is in `.env.example`, tests really use `.env`, `check_env.py` works. |
| `.github/workflows/ci.yml`, `docker-compose.yml`, `.env.example` (root) | CI builds its `.env` from `.env.example` with fresh random keys; Docker database login comes from a `.env` file. |
| `README.md`, `documentation/DEPLOYMENT.md`, `documentation/DOCUMENT_PIPELINE.md` | Steps updated. |

Not changed: app rules that are not machine settings (login lifetime 15 min / 7 days, request limits per minute) stay in code, as before. Tell me if you want them in `.env` too.

## 2. Dependencies added
None.

## 3. Database migrations
None.

## 4. Automated tests (cloud)
- Backend: **249 passed** (243 + 6 new), ruff clean, `manage.py check` OK, no missing migrations.
- Frontend: 55 passed, typecheck + lint clean, `next build` OK (reads `BACKEND_URL` from `backend\.env`).
- Evaluation: 184 passed; evaluate.py runs.

## 5. Accuracy
No change (no reading or extraction code changed). India smoke run: all must-read values found.

## 6. Windows PowerShell steps
See the steps sent with this report (same as below).

```powershell
cd D:\ANURAG\PROJECT\Mail2Ledger-AI\backend
.\.venv\Scripts\Activate.ps1
python check_env.py --add
python check_env.py
python -m pytest -q
```
