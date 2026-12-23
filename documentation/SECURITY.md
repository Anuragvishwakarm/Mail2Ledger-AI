# Security

Status of the 15 Phase 1 security requirements. "M1" means done in Milestone 1.

| # | Requirement | Status | How |
| --- | --- | --- | --- |
| 1 | HTTPS in production | M1 (config) | `prod.py`: SSL redirect, HSTS, Secure cookies; refuses `DEBUG=True` |
| 2 | OAuth 2.0 | M3 | Backend-only authorization code flow with PKCE (S256); client secret only in backend env |
| 3 | State validation | M3 | Random state stored hashed, single use, 10-minute expiry, and must match an httpOnly cookie set in the same browser |
| 4 | CSRF protection | M1 | SameSite=Lax cookies + `X-CSRFToken` double submit on all writes, incl. login |
| 5 | Token encryption | M3 | Fernet / MultiFernet, `TOKEN_ENCRYPTION_KEYS` from env, rotation command |
| 6 | Environment secrets | M1 | `django-environ`; `.env` git-ignored; app fails to start without a secret key |
| 7 | Database access control | M1 (dev) | Dedicated non-superuser DB role; prod hardening in Milestone 7 |
| 8 | User-level isolation | M3 | Every connection query filtered by `request.user` plus `IsConnectionOwner`; other users get 404; tested |
| 9 | API authentication | M1 | JWT in httpOnly cookies, 15-minute access, 7-day rotating refresh with blacklist |
| 10 | Rate limiting | M1, M3 | DRF throttles on login, register, password reset, Gmail connect; Redis cache in prod |
| 11 | Secure logging | M1 | `common/logging.py` redacts tokens, codes, JWTs, passwords, secrets |
| 12 | Revocation on disconnect | M3 | Google revoke + local wipe (wipe happens even if Google is down) |
| 13 | No secrets in frontend | M1 | Frontend env holds only `BACKEND_URL`, server-side |
| 14 | No tokens in responses | M1 | Tokens only in httpOnly cookies; tested |
| 15 | Audit logging | M3 | `ConnectionEvent` rows with IP and user agent |

Other measures in place: Django password validators (min 10 chars, common and numeric checks);
login errors never reveal whether an email exists; password reset never reveals it either; reset
links expire after 1 hour and work once; open-redirect protection on `?next=`; security headers
(`X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`) on the frontend.

OAuth details: Google ID tokens are verified (signature, audience, issuer, expiry) with the official
`google-auth` library; the account is identified by Google's stable `sub`; granted scopes are
checked and a partial grant is revoked; the redirect URI and post-login page are fixed in settings;
refresh runs under a database row lock; `invalid_grant` marks the account `access_revoked`.
Only `openid email profile` are requested until `GMAIL_READ_ENABLED=True` adds `gmail.readonly` (Milestone 6). The inbox preview fetches headers and snippets only, stores nothing, and never logs message content. No modify,
send or delete scope is ever requested.

## Milestone 7 security review (2026-12-08)

Reviewed: token storage and encryption, OAuth flow, scopes, user isolation, cookies and CSRF,
logging, rate limiting, error responses, frontend headers, dependencies, production settings.

| Finding | Risk | Fix |
| --- | --- | --- |
| The Django dev server printed the full Google callback URL, including the one-time authorization code | Low (code is single-use, PKCE-bound, already spent) but breaks "never log authorization codes" | Redaction filter now also applies to the `django.server` log; production `gunicorn.conf.py` logs paths without query strings |
| Changing or resetting the password did not end other logged-in sessions | Medium (a stolen session survived a password change) | All refresh tokens are blacklisted on password change and reset; this browser gets fresh tokens |
| Behind a reverse proxy every request would share the proxy's IP, so login rate limits and audit IPs would be wrong; `X-Forwarded-For` is client-controlled | Medium in production | `TRUSTED_PROXY_COUNT` setting; the IP is read from the header only for the configured number of trusted proxies |
| Production could start with a weak secret key, no encryption key or plain-http URLs | Medium | `prod.py` refuses to start in those cases |
| No Content-Security-Policy on the frontend | Low | CSP added: only our own origin for scripts, styles, fonts and requests; no framing |

Checked and unchanged (already correct): tokens encrypted at rest and never serialized; ID token
signature and audience verified; state hashed, single use, expiring and bound to the browser;
PKCE S256; fixed redirect URLs; minimal read-only scopes; every connection query scoped to the
user (other users get 404); refresh under a row lock; `invalid_grant` handled; disconnect revokes
at Google and wipes locally; message content never stored or logged; CSRF on every cookie write.

Dependency scan: `pip-audit` (backend, base + prod requirements) and `npm audit` (frontend) found
0 known vulnerabilities on 2026-12-08.

Known limits, accepted for Phase 1: access tokens of other sessions stay valid up to 15 minutes
after a password change; Next.js needs `'unsafe-inline'` scripts for hydration; public launch needs
Google verification and a CASA assessment for the restricted `gmail.readonly` scope.
