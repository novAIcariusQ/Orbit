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

The API schema the frontend works against: `https://localhost/openapi.json`.
Interactive docs live at `/docs` in development only.

## Layout

```
app/        FastAPI app: core/ db/ middleware/ models/, main.py, worker.py, cli.py
migrations/ Alembic revisions
tests/      pytest
scripts/    up.ps1, up.sh, backup loop, restore, ASCII check
docs/       session contract, infrastructure notes
Caddyfile, docker-compose.yml, Dockerfile, .env.example
```

## Documentation

| Document | Contents |
|---|---|
| `docs/session-contract.md` | Session storage, the current-user object, `write_audit_log`, error shapes |
| `docs/infrastructure.md` | Security perimeter, HTTPS and Caddy, backups and restore, zone ownership |
