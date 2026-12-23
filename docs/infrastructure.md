# Infrastructure notes

Details behind the one-command start: what comes up, how the perimeter is
protected, how HTTPS works, how backups are made and restored, and who owns what.

## What comes up

| Service | Role |
|---|---|
| `proxy` | Caddy: HTTPS (Let's Encrypt) and security headers |
| `api` | FastAPI: service endpoints and the business API |
| `db` | PostgreSQL 16 (data lives in the `pgdata` volume) |
| `redis` | Redis 7: background queue and rate-limit counters |
| `worker` | ARQ: GitHub webhooks, the 15-minute sync, retries |
| `backup` | daily `pg_dump` into the `./backups` directory |

The API, the database and Redis are published on `127.0.0.1` only: public traffic
goes through the proxy over HTTPS, and the loopback ports exist for local tools
such as `psql`, `redis-cli`, `alembic` and the acceptance tests.

## Security perimeter

| Rule | Where it lives |
|---|---|
| Cyrillic banned server-side: HTTP 422 with the offending field | `app/middleware/cyrillic.py` |
| GitHub webhook paths exempt, raw body untouched for the HMAC check | `CYRILLIC_EXEMPT_PREFIXES` |
| CORS closed by default (same-origin only) | `CORS_ORIGINS`, empty by default |
| HTTPS, HSTS, `nosniff`, frame and referrer policy | `Caddyfile` |
| Real client address behind the proxy | `--forwarded-allow-ips` in the `Dockerfile` |
| Guest links store only the SHA-256 of the token | `app/models/share_link.py` |
| Secrets come from the environment, never from the repository | `.env` (git-ignored) |
| Session and audit seams | `docs/session-contract.md` |

Two rules are easy to break by accident and worth remembering:

* the Cyrillic guard must not read the body of an exempt path - the webhook
  signature is computed over the raw bytes, and any read would invalidate it;
* `--forwarded-allow-ips` is what makes per-IP rate limiting and admin lockout
  work at all, because without it every request looks like it came from Caddy.

## HTTPS and Caddy

HTTPS is configured by `DOMAIN` and `ACME_EMAIL` in `.env`. With a real domain
Caddy obtains a Let's Encrypt certificate on its own and renews it; HTTP is
redirected to HTTPS with `308`.

With `DOMAIN=localhost` Caddy uses its own internal CA, so the browser shows a
certificate warning and asks you to trust it. That is expected in development.
Caddy stores its certificates in the `caddydata` volume, so they survive a restart
of the container.

## Backups and restore

The `backup` service runs `pg_dump` once a day into `./backups`, writes the archive
with `umask 077` (a dump holds every record of the platform), verifies that the
gzip stream is readable, and deletes archives older than `BACKUP_RETENTION_DAYS`.

Restoring:

```bash
./scripts/restore_db.sh backups/orbit-20261223T031500Z.sql.gz
```

The script stops `api` and `worker`, loads the dump into the database and starts
them again. The restore path has been verified: a dump was loaded into a separate
database and the schema was intact.

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request:

1. `ruff check .` and the ASCII-only check;
2. `pytest` against real PostgreSQL 16 and Redis 7, plus `alembic upgrade head`
   and `alembic check` (migrations must match the models);
3. `docker compose config` and the image build;
4. `node --test` for the interface: Cyrillic rules and translations.

## Ownership of the zones

* **Backend** - models and business logic (Backlog, GitHub integration, People,
  Proposals, Org Graph) and the module APIs.
* **Frontend** - the whole interface, EN/PT localisation, the Cyrillic input ban
  in the browser, and the Cytoscape.js graph.
* **DevOps / Security / QA** - infrastructure and CI/CD, access and audit, tests,
  acceptance.

Two seams join the zones: the session contract (the current user and their OAuth
token) and the `write_audit_log(...)` helper, both described in
`docs/session-contract.md`. The frontend works against the shared OpenAPI.

Two foreign keys stay open until the other side lands: `users.person_id` points at
the People card and `share_links.task_id` at a backlog task. The columns already
store the identifiers, so adding the constraints later changes no application code.
