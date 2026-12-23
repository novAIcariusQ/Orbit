"""Maintenance commands: python -m app.cli <command>."""

from __future__ import annotations

import argparse
import asyncio
import secrets
import sys

from app.core.config import get_settings


def cmd_generate_secrets(_args: argparse.Namespace) -> int:
    print("SECRET_KEY=" + secrets.token_urlsafe(48))
    print("# TOKEN_ENCRYPTION_KEY comes in stage 3 (GitHub token encryption)")
    return 0


async def _doctor() -> int:
    from app.core.redis import ping_redis
    from app.db.session import ping_database

    settings = get_settings()
    print(f"app={settings.app_name} env={settings.environment} domain={settings.domain}")

    db_ok = await ping_database()
    print(f"database: {'ok' if db_ok else 'FAIL'}")

    redis_ok = await ping_redis()
    print(f"redis:    {'ok' if redis_ok else 'FAIL'}")

    missing = settings.missing_secrets()
    print("not configured: " + (", ".join(missing) if missing else "none"))

    return 0 if (db_ok and redis_ok) else 1


def cmd_doctor(_args: argparse.Namespace) -> int:
    return asyncio.run(_doctor())


def cmd_create_admin(_args: argparse.Namespace) -> int:
    """Create the first administrator (arrives in stage 3)."""
    print(
        "Not implemented yet: creating an admin user is part of stage 3 "
        "(Argon2id, lockout after 5 failures, TOTP 2FA).",
        file=sys.stderr,
    )
    return 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="Orbit maintenance commands",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    generate = sub.add_parser("generate-secrets", help="print SECRET_KEY for .env")
    generate.set_defaults(func=cmd_generate_secrets)

    doctor = sub.add_parser("doctor", help="check database and Redis availability")
    doctor.set_defaults(func=cmd_doctor)

    create_admin = sub.add_parser("create-admin", help="create an admin user (stage 3)")
    create_admin.add_argument("--login", help="admin login")
    create_admin.add_argument("--email", help="admin email")
    create_admin.set_defaults(func=cmd_create_admin)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
