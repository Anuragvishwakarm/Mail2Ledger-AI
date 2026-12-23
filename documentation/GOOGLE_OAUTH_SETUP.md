# Google OAuth setup (Milestone 2)

Done once in the Google Cloud Console with the Google account that will own the app.

1. Create a project at https://console.cloud.google.com/ named `mail2ledger-dev`.
2. APIs & Services, Library: enable **Gmail API**.
3. Google Auth Platform, **Branding**: app name "Mail2Ledger AI", support email, developer contact.
4. **Audience**: User type External, status Testing. Add your own Gmail and any development Gmail
   accounts as test users (max 100).
5. **Data Access**: add `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile`.
   Add `https://www.googleapis.com/auth/gmail.readonly` only at Milestone 6. Nothing else.
6. **Clients**, Create client: Web application, name `mail2ledger-backend-dev`.
   Authorized redirect URI, exactly:
   `http://localhost:8000/api/v1/email-connections/gmail/callback/`
7. Put the Client ID and Client Secret in `backend/.env` as `GOOGLE_CLIENT_ID` and
   `GOOGLE_CLIENT_SECRET`, and set `GOOGLE_REDIRECT_URI` to the URI above.
   Never paste them in chat, commit them, or put them in the frontend.

## Milestone 6: add Gmail read-only access

Before you start: every Gmail you want to use must be listed under **Audience > Test users**.
While the app is in Testing mode, Google refuses `gmail.readonly` for any other account.

8. Data Access, Add or remove scopes: tick `https://www.googleapis.com/auth/gmail.readonly`
   (type "gmail.readonly" in the filter). Update, Save. Do not add any other Gmail scope.
9. `backend/.env`: make sure the line `GMAIL_READ_ENABLED=True` exists (older copies of `.env`
   do not have it; add it by hand), then restart the backend.
10. Each existing connection shows "Allow Gmail access" once; press it and approve.

Testing-mode limits: once `gmail.readonly` is requested, test users' authorizations expire after
7 days, and an "unverified app" screen appears (click Continue). Before real customers can connect,
Google must verify the app and a yearly security assessment (CASA) is required for restricted scopes.
