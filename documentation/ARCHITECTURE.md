# Architecture

Two apps and one database. No microservices, no background workers in Phase 1.

```
Browser ──> Next.js (frontend, :3000) ──/api/* rewrite──> Django REST API (:8000) ──> PostgreSQL
                                                                 │
                                                                 └──> Google OAuth + Gmail API (from Milestone 3)
```

- The browser only talks to the Next.js origin. `next.config.ts` forwards `/api/*` to Django, so
  auth cookies are first-party and no CORS is needed.
- Django owns all security decisions. The Next.js `proxy.ts` route guard only checks that a session
  marker cookie exists, to redirect logged-out visitors quickly.
- Google is reached only from the backend. The frontend never sees Google tokens or secrets.

## Backend layout (`backend/`)

| Path | Purpose |
| --- | --- |
| `config/settings/base.py` | All settings, read from environment variables |
| `config/settings/{dev,test,prod}.py` | Per-environment overrides; `prod` refuses insecure settings |
| `config/urls.py` | `/api/v1/` routes, `/api/schema/`, `/api/docs/` (Swagger) |
| `apps/accounts/models.py` | Custom `User` (email login, full name) |
| `apps/accounts/authentication.py` | Reads the JWT from the httpOnly cookie; enforces CSRF on writes |
| `apps/accounts/cookies.py` | Sets and clears auth cookies |
| `apps/accounts/views.py` | Register, login, logout, refresh, me, password change and reset |
| `apps/accounts/throttles.py` | Rate limits for login, register and password reset |
| `common/exceptions.py` | One error shape: `{"error": {"code", "message", "details"}}` |
| `common/logging.py` | Log filter that redacts tokens, codes and passwords |
| `common/crypto.py` | Fernet/MultiFernet encryption of OAuth tokens, key rotation |
| `apps/email_connections/models.py` | `EmailConnection`, `OAuthState`, `ConnectionEvent` |
| `apps/email_connections/views.py` | Connect, Google callback, list/detail/status/refresh/disconnect, summary |
| `apps/email_connections/services.py` | Connect flow (state, PKCE), callback handling, disconnect, dashboard summary |
| `apps/email_connections/token_manager.py` | Encrypt and store tokens, refresh under a row lock, status changes |
| `apps/email_connections/providers/base.py` | Provider interface (Outlook can be added later as one new provider) |
| `apps/email_connections/providers/gmail/oauth.py` | Google auth URL, code exchange, ID token check, refresh, revoke |
| `apps/email_connections/providers/gmail/scopes.py` | Scope lists: identity only now, `gmail.readonly` from Milestone 6 |
| `apps/email_connections/management/commands/` | `generate_encryption_key`, `rotate_token_encryption`, `purge_oauth_states` |

## Frontend layout (`frontend/`)

| Path | Purpose |
| --- | --- |
| `app/(auth)/` | Login, register, forgot and reset password pages |
| `app/(app)/` | Logged-in pages inside the app shell: dashboard, email connections, settings |
| `components/connections/` | Connect button flow, account rows, status badges, callback messages |
| `services/connections.ts`, `hooks/useConnections.ts` | Email connection API calls and queries |
| `proxy.ts` | Route guard (Next.js 16 name for middleware) |
| `services/api.ts` | Fetch wrapper: CSRF header, silent session refresh, typed errors |
| `services/auth.ts` | Auth API calls |
| `hooks/useAuth.ts` | Current user query and logout |
| `lib/validation.ts` | Form validation (zod) |
| `components/` | UI building blocks, auth forms, app shell, settings forms |
| `types/api.ts` | Types matching the API contract |

## Gmail connection flow

1. User presses **Connect Gmail**. Frontend calls `POST /api/v1/email-connections/gmail/connect/`.
2. Backend saves a one-time `OAuthState` (hashed state, encrypted PKCE verifier, 10 minutes), sets a
   short-lived httpOnly cookie with the state, and returns Google's sign-in URL.
3. Browser goes to Google; the user picks an account and approves (or cancels).
4. Google redirects to `GET /api/v1/email-connections/gmail/callback/`.
5. Backend checks the state (exists, not expired, single use, same browser), exchanges the code with
   the PKCE verifier, verifies the signed ID token, checks the granted scopes.
6. Tokens are encrypted and saved on the `EmailConnection` for (user, gmail, Google account id).
7. Backend redirects to `/email-connections?result=...` and the page shows the outcome.

Access tokens are refreshed on demand (no background jobs). `token_manager.get_valid_access_token()`
is the single entry point later modules will use.
