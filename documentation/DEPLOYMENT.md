# Deployment guide

Phase 1 runs as two processes behind one HTTPS domain. Example domain: `app.example.com`.

```
Internet ──HTTPS──> nginx or Caddy (TLS, sets X-Forwarded-For)
                       └──> Next.js  (npm run start, :3000)
                               └── /api/* ──> Django via gunicorn (:8000) ──> PostgreSQL 17
                                                                         └──> Redis (rate-limit cache)
```

Everything, including the Google callback, is served from `https://app.example.com`. The browser never
talks to Django directly.

## 1. Server prerequisites

Linux server (e.g. Ubuntu 24.04), Python 3.12+, Node.js 22 LTS, PostgreSQL 17, Redis 7, nginx or Caddy,
a domain with HTTPS (Caddy gets certificates automatically; with nginx use certbot).

## 2. Database

Create a database and a dedicated, non-superuser role that owns only that database:

```sql
CREATE ROLE mail2ledger LOGIN PASSWORD '<strong random password>';
CREATE DATABASE mail2ledger OWNER mail2ledger;
```

Do not expose port 5432 to the internet. Turn on daily backups. **Never store the token encryption
key in the same backup as the database.**

## 3. Backend

```bash
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements/prod.txt
```

`backend/.env` (or real environment variables / a secret manager). Every name in
`backend/.env.example` must be present (the code has no built-in values); check with `python check_env.py`.
Also set `BACKEND_URL`, `SECURE_SSL_REDIRECT=True` and the document/OCR lines from `.env.example`:

```
DJANGO_SETTINGS_MODULE=config.settings.prod
DJANGO_SECRET_KEY=<60+ random characters>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=app.example.com
DATABASE_URL=postgres://mail2ledger:<password>@localhost:5432/mail2ledger
FRONTEND_URL=https://app.example.com
CSRF_TRUSTED_ORIGINS=https://app.example.com
COOKIE_SECURE=True
TRUSTED_PROXY_COUNT=1
REDIS_URL=redis://localhost:6379/0
GOOGLE_CLIENT_ID=<production client id>
GOOGLE_CLIENT_SECRET=<production client secret>
GOOGLE_REDIRECT_URI=https://app.example.com/api/v1/email-connections/gmail/callback/
TOKEN_ENCRYPTION_KEYS=<from: python manage.py generate_encryption_key>
GMAIL_READ_ENABLED=True
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=<smtp host>
EMAIL_HOST_USER=<smtp user>
EMAIL_HOST_PASSWORD=<smtp password>
DEFAULT_FROM_EMAIL=Mail2Ledger AI <no-reply@example.com>
```

Production settings refuse to start if DEBUG is on, cookies are not Secure, the secret key is weak,
the encryption key is missing, or URLs are not https.

```bash
python manage.py migrate
python manage.py check --deploy      # expect only the HSTS preload note
gunicorn -c gunicorn.conf.py config.wsgi
```

`gunicorn.conf.py` logs request paths without query strings, so OAuth codes never reach access logs.
Run gunicorn under systemd (Restart=always). Schedule `python manage.py purge_oauth_states` daily.

## 4. Frontend

`BACKEND_URL` is read when the app is **built**:

```bash
cd frontend
npm ci
BACKEND_URL=http://127.0.0.1:8000 npm run build
npm run start -- -p 3000
```

Run it under systemd as well.

## 5. Reverse proxy (Caddy example)

```
app.example.com {
    reverse_proxy 127.0.0.1:3000
}
```

Caddy sets `X-Forwarded-For` and `X-Forwarded-Proto`. With nginx, set
`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` and
`proxy_set_header X-Forwarded-Proto $scheme;`, and keep `TRUSTED_PROXY_COUNT=1`.

## 6. Google Cloud for production

1. Use a separate Google Cloud project (`mail2ledger-prod`) from development.
2. Clients: add the redirect URI `https://app.example.com/api/v1/email-connections/gmail/callback/`.
3. Branding: verified domain, home page, privacy policy and terms of service URLs.
4. `gmail.readonly` is a **restricted** scope. To let the public connect (beyond 100 test users),
   submit the app for Google verification. Restricted scopes also need a yearly third-party
   security assessment (CASA). Plan several weeks and a fee.
   https://developers.google.com/identity/protocols/oauth2/production-readiness/overview

## 7. Encryption key care

- Keep `TOKEN_ENCRYPTION_KEYS` in a secret manager and in one offline backup.
- If it is lost, every user must reconnect Gmail (no data is lost otherwise).
- To rotate: put the new key first (`new,old`), restart, run `python manage.py rotate_token_encryption`,
  then remove the old key and restart.

## 8. After deploying

- [ ] `https://app.example.com` loads; http redirects to https
- [ ] Register, log in, connect Gmail, open Inbox Preview, disconnect
- [ ] `/api/docs/` decision: keep it, or block it at the proxy for the public
- [ ] Backups and log rotation configured
