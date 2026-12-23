# Development roadmap (Phase 1)

| Milestone | Scope | Status |
| --- | --- | --- |
| 1. Project foundation | Backend + frontend projects, PostgreSQL, env config, authentication, Swagger, docs | **Done (confirmed on your PC)** |
| 2. Google Cloud configuration | Cloud project, Gmail API, consent screen, OAuth client, test users | **Done (your Google project works)** |
| 3. Gmail OAuth backend | Connect, state + PKCE, callback, ID token, encrypted tokens, refresh | **Done (real Gmail connected 2026-12-08)** |
| 4. Gmail connection frontend | Email Connections page, connect, status, disconnect | **Done (real Gmail connected 2026-12-08)** |
| 5. Multiple account support | Several Gmail accounts, duplicates, isolation | **Done (built and tested; two-account check on your PC in the final checklist)** |
| 6. Basic email retrieval | `gmail.readonly`, message list, search, pagination | **Done (real Gmail inbox shown 2026-12-08)** |
| 7. Security and final testing | Reviews, revoked access, full test runs, deployment docs | **Done (see PHASE1_COMPLETION_REPORT.md)** |

## Milestone 1 acceptance

"User can register, login, and access a protected dashboard."
Verified on 2026-12-08: automated tests pass, and an end-to-end run through the Next.js proxy
registered a user, read `/auth/me`, opened `/dashboard`, refreshed the session, logged out, and was
then refused (401) and redirected to `/login`.

## Milestones 3 and 4 acceptance

"A real Gmail account can be connected securely" and "User can connect and disconnect Gmail through
the frontend". All automated tests pass with mocked Google responses. The real-Gmail check needs
your Google setup (Milestone 2); see `TESTING_CHECKLIST.md`.

## After Phase 1

Phase 2 (email monitoring) starts only after you approve. Before any public launch, plan Google
OAuth verification and the CASA security assessment (see `DEPLOYMENT.md`).

## Document reading (approved 2026-12-08)

Phase 2 (background monitoring) is postponed. Next is document reading into Excel, milestones D1 to D7.
See `DOCUMENT_PIPELINE.md`. D1 (choose emails and attachments), D2 (worker + digital PDF text), D3 (OCR), D4 (layout), D5 (extraction + review) and D6 (Excel / CSV download) are done. Next: D7 (accuracy, security, tests).
