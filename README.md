# Orbit

Internal platform for the organisation: a single GitHub backlog, a people
directory, an organisation graph, and a proposal intake reviewed by admins.

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, SQLAlchemy 2.0 (async), Alembic |
| Database | PostgreSQL 16 |
| Queue | Redis 7 + ARQ (webhooks, 15-minute sync, retries) |
| Frontend | HTML + CSS + JavaScript, no framework; Cytoscape.js for the graph |
| Deployment | Docker Compose, Caddy (HTTPS), GitHub Actions |

## Start with one command

```powershell
.\scripts\up.ps1
```

If Windows blocks the script, bypass the execution policy:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\up.ps1
```

Linux and macOS: `./scripts/up.sh`

The script checks Docker, creates `.env`, generates `SECRET_KEY`, builds the image,
starts every container, waits for the API, applies migrations and prints the address.
Running it again is safe.

## Start without Docker

```bash
pip install -r requirements-dev.txt
python -m devserver
```

The whole platform with made-up data on `http://127.0.0.1:8100`; see
`devserver/README.md` for the accounts.

## Main commands

```bash
docker compose ps                                    # container status and health
docker compose logs -f api                           # API logs
docker compose exec api alembic upgrade head         # apply migrations
docker compose exec api alembic revision --autogenerate -m "add users"
docker compose exec api python -m app.cli doctor     # database and Redis check
docker compose exec api python -m app.cli generate-secrets
python scripts/check_no_cyrillic.py                  # the repository stays ASCII-only
ruff check .                                         # static analysis
pytest                                               # tests
```

The first administrator arrives in stage 3 (authentication):

```bash
docker compose exec api python -m app.cli create-admin --login admin --email admin@example.org
```

The API schema the frontend works against: `https://localhost/openapi.json`
(development only, production hides it).
Interactive docs live at `/docs` in development only.

## Connect GitHub App

1. Set `GITHUB_APP_ID`, `GITHUB_APP_SLUG` and `GITHUB_WEBHOOK_SECRET` in `.env`.
   Place the App private key at `secrets/github-app.pem`. Compose mounts that
   directory read-only in the API and worker containers. The key must be
   readable by the container user (UID 10001).
2. Give the App Issues read/write, Metadata read, Members read and organisation
   Projects read/write. Install it in each connected organisation.
3. Set the webhook URL to `https://<domain>/api/webhooks/github`. Enable issue,
   issue-comment, label, milestone, repository, member, organisation,
   installation and Projects v2 webhooks for the enabled permissions.
4. Apply the migrations and run both `api` and `worker`. The worker discovers
   installations on startup and reconciles every 15 minutes. **Admin → GitHub**
   can also schedule a reconciliation and display its errors.

The OAuth token is provided by the authentication service through `CurrentUser`.
Proposal status email uses the configured SMTP server and the public `DOMAIN`.

The PostgreSQL integration tests use a migrated, isolated database and mock the
GitHub HTTP endpoints:

```sh
ORBIT_PRODUCT_INTEGRATION=1 pytest
```

## Layout

```
app/        FastAPI app: api/ services/ core/ db/ middleware/ models/, main.py, worker.py, cli.py
frontend/   the interface: plain HTML, CSS and JavaScript modules, no build step
devserver/  the same API on made-up data, for development
migrations/ Alembic revisions
tests/      pytest
scripts/    up.ps1, up.sh, backup loop, restore, ASCII check
docs/       session contract, infrastructure notes
Caddyfile, docker-compose.yml, Dockerfile, .env.example
```

## Documentation

New to the team? Start with the [step-by-step guide in Russian](docs/guide-ru.md) for
the backend and DevOps developers. The English documents below win where they differ.

| Document | Contents |
|---|---|
| [`docs/guide-ru.md`](docs/guide-ru.md) | In Russian: setup without Docker, tasks and order of work for backend and DevOps |
| `docs/api-guide.md` | Start here: how the API is built and how to fill in a method |
| `docs/backend-guide.md` | What the backend developer implements, in which order |
| `docs/devops-guide.md` | What the DevOps developer implements, what is already done |
| `docs/frontend-guide.md` | How the interface is built and how to add a screen |
| `docs/session-contract.md` | Session storage, the current-user object, `write_audit_log`, error shapes |
| `docs/infrastructure.md` | Security perimeter, HTTPS and Caddy, backups and restore, zone ownership |
