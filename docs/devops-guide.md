# DevOps, security and QA guide

Your part: access, perimeter, deployment and acceptance. Read `docs/api-guide.md`
first. The session contract stays in `docs/session-contract.md`.

## What you fill in

| File | Class | Stage |
|---|---|---|
| `app/services/auth.py` | `AuthService` | 1 |
| `app/services/access.py` | `AccessService` | 1 |
| `app/services/sharing.py` | `SharingService` | 1 |
| `app/services/proposals.py` | The spam checks in `open_form` and `submit` | 1 |
| `app/services/access.py` | `AuditService` | 2 |

Start with `AuthService.resolve_session`: every other route depends on it.
`python -m devserver --real auth access` runs your sign-in with made-up tasks.

## Already done, please do not repeat

| Requirement | Where |
|---|---|
| Cookie flags `HttpOnly`, `Secure`, `SameSite=Lax` and lifetime | `app/api/routes/auth.py` |
| CSRF: changes need the `X-Orbit-Request` header, and CORS is closed | `app/api/deps.py` |
| Member and admin permissions on every route | `app/api/deps.py`, `app/api/routes/` |
| Redirects after sign-in stay on the platform | `app/api/routes/auth.py` |
| CSV export, protected from spreadsheet formulas | `app/api/routes/admin.py` |
| Markdown sanitising | The browser, with DOMPurify; `nh3` is not needed |

## Changed in your code

* The Cyrillic guard could be passed with JSON that had no `Content-Type`, a `+json`
  type or UTF-16 encoding, and it skipped bodies over 8 MB. All four are closed.
* `users.login` was added with a migration: `create-admin --login` had no column to
  write to.
* `audit_logs.entity_label` was added with a migration: the journal names an object even
  after it is gone.

## Sign-in pages

| Page | Calls |
|---|---|
| `/login` | `GET /api/auth/github/start`, `POST /api/auth/email/request`, `.../verify` |
| `/login/email?token=...` | `POST /api/auth/email/verify` with the token; put this address in the mail |
| `/admin/login` | `POST /api/auth/admin/login`; repeated with `totp_code` after `totp_required` |

GitHub App settings: the callback is `https://<domain>/api/auth/github/callback`.
When sign-in fails, the route returns to `/login?error=<code>` by itself.

## Easy to miss

* An unknown address gets the same answer from `request_email_code`, and in about
  the same time: send the mail from a background job.
* The audit filter takes moments, not days: `created_from` is inclusive,
  `created_before` exclusive.
* Unknown, expired and revoked guest links answer alike: 404 `link_invalid`.
* Guest and proposal tokens are returned once; the database keeps SHA-256 only.
* The honeypot field is `website`. When it is filled, answer as if all went well.

## Acceptance checks

* `tests/test_api_access.py` covers permissions, CSRF, guest links and conflicts on
  the in-memory services. Run the same scenarios on the real ones before release.
* `tests/test_security_acceptance.py` and `tests/test_final_qa.py` cover sign-in,
  2FA, the Cyrillic guard, guest links, anti-spam and the per-IP limits on the
  real services; they need PostgreSQL and Redis on `localhost`.
* `tests/test_product_backend.py` covers the real backlog, people, graph,
  proposals, webhooks and sync; set `ORBIT_PRODUCT_INTEGRATION=1` with a migrated,
  isolated database.
* The dev server starts with 5,000 tasks, which suits the 2 s and 300 ms checks of
  the interface. For a real database, seed and measure with
  `scripts/seed_backlog.py` and `scripts/measure_backlog.py`.
* Titles starting with `[conflict]` and `[github-down]` show the error dialogs.

## Added for the final step

* The two deferred foreign keys (`users.person_id`, `share_links.task_id`) are now
  validated by migration `9101e96c6ac0`.
* Sign-in is limited per IP: 20 failed attempts in 15 minutes, and 10 e-mail-code
  requests per hour, both through `app/security/ratelimit.py`.
* The sign-in code and the proposal-status link are sent through the ARQ worker
  (`send_login_code`, `send_proposal_status`). Without SMTP the worker logs them at
  WARNING in development and fails in production.
* `docs/infrastructure.md` documents the security perimeter, HTTPS, backups and
  CI; `docs/session-contract.md` documents the session and audit seams.
