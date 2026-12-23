#!/bin/sh
# Daily PostgreSQL backup: pg_dump -> gzip -> integrity check -> prune old files.
# Started by the `backup` service from docker-compose.yml.
#
# Keep this file ASCII-only: container logs stay readable in any console.
set -eu

# Dumps contain every record of the platform: keep them readable by the owner only.
umask 077

interval="${BACKUP_INTERVAL_SECONDS:-86400}"
retention="${BACKUP_RETENTION_DAYS:-7}"
backup_dir="${BACKUP_DIR:-/backups}"

mkdir -p "$backup_dir"
echo "[backup] start: interval=${interval}s retention=${retention}d dir=${backup_dir}"

while true; do
    stamp="$(date -u +%Y%m%dT%H%M%SZ)"
    file="${backup_dir}/orbit-${stamp}.sql.gz"

    if pg_dump --no-owner --no-privileges | gzip > "$file" && gzip -t "$file"; then
        echo "[backup] done: $file ($(du -h "$file" | cut -f1))"
    else
        echo "[backup] ERROR: dump failed, file removed" >&2
        rm -f "$file"
    fi

    find "$backup_dir" -type f -name 'orbit-*.sql.gz' -mtime "+${retention}" -delete
    sleep "$interval"
done
