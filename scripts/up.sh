#!/bin/sh
# Orbit: bring the project up with a single command (Linux/macOS).
#   ./scripts/up.sh
# What it does: creates .env, generates SECRET_KEY, builds the image, starts the
# containers, waits for the API to become healthy and applies migrations.
set -eu

cd "$(dirname "$0")/.."

if ! docker version >/dev/null 2>&1; then
    echo "[!] Docker is not responding. Start Docker and run the script again." >&2
    exit 1
fi

if [ ! -f .env ]; then
    cp .env.example .env
    if command -v python3 >/dev/null 2>&1; then
        secret="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
    else
        secret="$(openssl rand -base64 48 | tr -d '\n')"
    fi
    sed -i.bak "s|^SECRET_KEY=.*|SECRET_KEY=${secret}|" .env
    rm -f .env.bak
    echo "[+] .env created, SECRET_KEY generated"
    echo "[!] Fill in GITHUB_* , SMTP_* and TOKEN_ENCRYPTION_KEY in .env"
else
    echo "[=] .env already exists, leaving it untouched"
fi

docker compose up -d --build

echo "[*] waiting for the api container to become healthy..."
deadline=$(( $(date +%s) + 180 ))
while :; do
    container="$(docker compose ps -q api || true)"
    state="unknown"
    if [ -n "$container" ]; then
        state="$(docker inspect --format '{{.State.Health.Status}}' "$container" 2>/dev/null || echo unknown)"
    fi
    [ "$state" = "healthy" ] && break
    if [ "$(date +%s)" -gt "$deadline" ]; then
        echo "[!] api did not become healthy within 3 minutes. Last API log lines:" >&2
        docker compose logs --tail 25 api >&2
        exit 1
    fi
    sleep 3
done

docker compose exec -T api alembic upgrade head

domain="$(sed -n 's/^DOMAIN=\([^[:space:]#]*\).*/\1/p' .env)"
echo "[+] Ready. Open https://${domain}"
echo "    First admin: docker compose exec api python -m app.cli create-admin (stage 3)"
