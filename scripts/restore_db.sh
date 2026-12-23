#!/bin/sh
# Restore the database from a dump:
#   ./scripts/restore_db.sh backups/orbit-20261223T031500Z.sql.gz
# The database must be running; api and worker are stopped for the restore.
set -eu

if [ "$#" -ne 1 ]; then
    echo "Usage: $0 <path to .sql.gz>" >&2
    exit 2
fi

dump="$1"
if [ ! -f "$dump" ]; then
    echo "File not found: $dump" >&2
    exit 2
fi

echo "[restore] stopping api and worker"
docker compose stop api worker

echo "[restore] loading $dump"
gunzip -c "$dump" | docker compose exec -T db psql -U "${POSTGRES_USER:-orbit}" -d "${POSTGRES_DB:-orbit}"

echo "[restore] starting api and worker"
docker compose start api worker

echo "[restore] done. Verify with: docker compose exec api python -m app.cli doctor"
