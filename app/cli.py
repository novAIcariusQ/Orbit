"""Maintenance commands: python -m app.cli <command>."""

from __future__ import annotations

import argparse
import asyncio
import secrets
import sys

from app.core.config import get_settings


def cmd_generate_secrets(_args: argparse.Namespace) -> int:
    from cryptography.fernet import Fernet

    print("SECRET_KEY=" + secrets.token_urlsafe(48))
    print("TOKEN_ENCRYPTION_KEY=" + Fernet.generate_key().decode("ascii"))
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


def cmd_create_admin(args: argparse.Namespace) -> int:
    """Create the first administrator (Argon2id, interactive password)."""
    return asyncio.run(_create_admin(args))


async def _create_admin(args: argparse.Namespace) -> int:
    from getpass import getpass

    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models.user import ROLE_ADMIN, User
    from app.security.password import hash_password

    password = args.password
    if password is None:
        password = getpass("Admin password: ")
        if password != getpass("Repeat password: "):
            print("Passwords do not match", file=sys.stderr)
            return 2
    if len(password) < 12:
        print("Password must be at least 12 characters", file=sys.stderr)
        return 2

    async with SessionLocal() as session:
        existing = await session.execute(
            select(User).where((User.login == args.login) | (User.email == args.email))
        )
        if existing.scalar_one_or_none() is not None:
            print("An account with this login or e-mail already exists", file=sys.stderr)
            return 2

        user = User(
            login=args.login,
            email=args.email,
            role=ROLE_ADMIN,
            password_hash=hash_password(password),
            locale="en",
        )
        session.add(user)
        await session.commit()
        print(f"Administrator created: id={user.id} login={user.login} email={user.email}")
    return 0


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

    create_admin = sub.add_parser("create-admin", help="create an admin user")
    create_admin.add_argument("--login", required=True, help="admin login")
    create_admin.add_argument("--email", required=True, help="admin email")
    create_admin.add_argument("--password", help="admin password (interactive when omitted)")
    create_admin.set_defaults(func=cmd_create_admin)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
