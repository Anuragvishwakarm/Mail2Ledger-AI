# Testing checklist

## Automated (run on every change)

Backend: `cd backend && pytest` (88 tests) and `ruff check .`
Frontend: `cd frontend && npm run lint && npm run typecheck && npm test` (30 tests)

| Area | Covered by | Milestone |
| --- | --- | --- |
| User registration (success, duplicate email, weak password, mismatch) | `apps/accounts/tests/test_auth.py` | 1 |
| User login (success, wrong password, unknown email, inactive, rate limit) | `test_auth.py` | 1 |
| Logout and refresh-token blacklisting, refresh rotation | `test_auth.py` | 1 |
| Unauthorized access (no cookie, tampered token) | `test_auth.py` | 1 |
| CSRF required on cookie-authenticated writes | `test_auth.py` | 1 |
| No tokens in API response bodies | `test_auth.py` | 1 |
| Password change and reset (one-time link, unknown email) | `test_auth.py` | 1 |
| Log redaction of secrets | `test_logging.py` | 1 |
| API client: CSRF header, silent refresh, error mapping | `frontend/tests/api.test.ts` | 1 |
| Login and register forms | `frontend/tests/auth-forms.test.tsx` | 1 |
| Route guard and open-redirect protection | `frontend/tests/proxy.test.ts`, `validation.test.ts` | 1 |
| OAuth initiation (PKCE, scopes, no secret in URL, not configured) | `email_connections/tests/test_oauth_flow.py` | 3 |
| OAuth state: unknown, expired, reused, other browser | `test_oauth_flow.py` | 3 |
| Callback: success, permission denied, invalid code, Google outage, bad ID token, missing scope | `test_oauth_flow.py` | 3 |
| Account identification by Google id, duplicates, reconnect, account mismatch | `test_oauth_flow.py` | 3 |
| Token encryption (raw DB has no plaintext, wrong key, rotation) | `test_crypto.py`, `test_oauth_flow.py` | 3 |
| Token refresh, revoked token (invalid_grant), temporary errors | `test_connections_api.py` | 3 |
| Disconnect (revoke, Google down, shared account), CSRF | `test_connections_api.py` | 3 |
| Cross-user access prevention on every endpoint | `test_connections_api.py` | 3 |
| Multiple accounts with separate credentials | `test_oauth_flow.py` | 3 |
| Connections page: list, connect redirect, disconnect confirm, result messages | `frontend/tests/connections.test.tsx` | 4 |
| Email list: headers, snippet, unread, metadata-only, pagination, search, page size cap | `email_connections/tests/test_messages.py` | 6 |
| Email list errors: missing scope, rate limit, outage, 401 retry, revoked, other user, no content in logs | `test_messages.py` | 6 |
| Inbox page: rows, Next/Previous, search, Allow Gmail access | `frontend/tests/inbox.test.tsx` | 6 |
| Password change/reset end other sessions; inactive users rejected; trusted-proxy client IP | `test_auth.py` | 7 |
| OAuth code redacted from server logs | `test_logging.py` | 7 |
| Production settings (`manage.py check --deploy`) | manual, see `DEPLOYMENT.md` | 7 |

A browser run (headless Chrome) on 2026-12-08 covered: logged-out redirect to login, register,
dashboard, Connect Gmail opening Google, Inbox Preview empty state, logout, and the protected
dashboard redirecting to login, with no Content-Security-Policy errors.
| Email list retrieval and pagination | | 6 |

## Manual check for Milestone 1 (on your PC)

- [ ] `http://localhost:3000` redirects to `/login`
- [ ] Register a new account; you land on the dashboard with your name
- [ ] Log out; visiting `/dashboard` sends you to `/login`
- [ ] Log in again; wrong password shows "Invalid email or password."
- [ ] Forgot password: the reset link appears in the backend window; it sets a new password once
- [ ] Settings: change name and password
- [ ] `http://localhost:8000/api/docs/` shows the API

## Real Gmail check for Milestones 2 to 4 (on your PC, after the Google setup)

- [ ] Email Connections page: press **Connect Gmail**; Google's account chooser opens (Milestone 2 done)
- [ ] Pick your test Gmail and allow; you return with "Your Gmail account is connected."
- [ ] The account shows with status Connected and today's date; the dashboard shows 1 connected
- [ ] Press Connect Gmail again and pick a second test Gmail; both are listed
- [ ] Press Connect Gmail and click Cancel on Google's page; you see "You cancelled..."
- [ ] Disconnect one account; it disappears, and in https://myaccount.google.com/permissions
      Mail2Ledger AI is removed for that Google account
- [ ] Log in as a second Mail2Ledger user; you do not see the first user's accounts

## Real Gmail check for Milestones 5 and 6

- [ ] Connect a second Gmail (must be a test user in Google Cloud); both show Connected
- [ ] Connect the first Gmail again; it is not duplicated ("already connected" message)
- [ ] After adding gmail.readonly: each account shows "Allow Gmail access"; press it and approve
- [ ] Inbox Preview: emails show sender, subject, snippet, date; unread ones are bold
- [ ] Next and Previous work; search "invoice" narrows the list
- [ ] Switch account in the dropdown; the other mailbox shows
- [ ] Disconnect one account; it disappears and Inbox Preview no longer offers it

## Final checks for Milestone 7 (on your PC)

- [ ] Revoked access: open https://myaccount.google.com/permissions, remove "Mail2Ledger AI".
      Then open Inbox Preview for that Gmail: it should say access was removed, and Email
      Connections should show **Access revoked** with **Reconnect**. Press Reconnect: it works again.
- [ ] Account isolation: log out, register a second Mail2Ledger user, open Email Connections and
      Inbox Preview: no Gmail from the first user is visible.
- [ ] Password change: log in on two browsers, change the password in one; within 15 minutes the
      other one is sent to the login page.
