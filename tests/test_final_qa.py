"""Final integration checks: per-IP limits, guest-page noindex, mail fallback."""

from __future__ import annotations

import logging
import uuid

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.errors import ApiError
from app.api.schemas.auth import AdminLogin
from app.core import redis as redis_module
from app.core.config import get_settings
from app.db import session as db_session
from app.main import app
from app.security import antispam, ratelimit, sessions
from app.services import auth as auth_module
from app.services.auth import AuthService

LOGIN_IP_PREFIX = "orbit:login:ip:"
EMAIL_IP_PREFIX = "orbit:email:ip:"


@pytest.fixture
async def database(monkeypatch):
    engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    monkeypatch.setattr(db_session, "engine", engine)
    monkeypatch.setattr(db_session, "SessionLocal", factory)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception as error:
        await engine.dispose()
        pytest.skip(f"PostgreSQL is not ready: {error}")
    yield factory
    await engine.dispose()


@pytest.fixture
async def cache(monkeypatch):
    client = Redis.from_url(get_settings().redis_url, decode_responses=True)
    for module in (redis_module, sessions, antispam, ratelimit, auth_module):
        monkeypatch.setattr(module, "redis_client", client)
    try:
        await client.ping()
    except Exception as error:
        await client.aclose()
        pytest.skip(f"Redis is not ready: {error}")
    yield client
    await client.aclose()


@pytest.fixture
async def browser():
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://orbit.test"
    )
    yield client
    await client.aclose()


async def _clear(client: Redis, prefix: str) -> None:
    keys = await client.keys(f"{prefix}*")
    if keys:
        await client.delete(*keys)


async def test_login_ip_limit_blocks_after_twenty_failures(database, cache) -> None:
    await _clear(cache, LOGIN_IP_PREFIX)
    address = f"198.51.100.{uuid.uuid4().int % 200}"

    async with database() as session:
        service = AuthService(session)
        for attempt in range(get_settings().login_ip_max_failures):
            with pytest.raises(ApiError) as error:
                await service.admin_login(
                    AdminLogin(login=f"ghost-{attempt}", password="wrong"), address
                )
            assert error.value.status == 401

        with pytest.raises(ApiError) as error:
            await service.admin_login(AdminLogin(login="ghost", password="wrong"), address)
        assert error.value.status == 429
        assert error.value.payload["code"] == "rate_limited"

    await _clear(cache, LOGIN_IP_PREFIX)


async def test_email_code_ip_limit_stops_the_eleventh_request(database, cache, monkeypatch) -> None:
    await _clear(cache, EMAIL_IP_PREFIX)
    address = f"198.51.100.{uuid.uuid4().int % 200}"

    async def noop(*_args, **_kwargs) -> None:
        return None

    monkeypatch.setattr(auth_module, "enqueue", noop)

    async with database() as session:
        service = AuthService(session)
        limit = get_settings().email_code_ip_rate_limit_per_hour
        for attempt in range(limit):
            await service.request_email_code(f"person{attempt}@example.org", address)

        with pytest.raises(ApiError) as error:
            await service.request_email_code("one-more@example.org", address)
        assert error.value.status == 429
        assert error.value.payload["code"] == "rate_limited"

    await _clear(cache, EMAIL_IP_PREFIX)


async def test_login_code_falls_back_to_the_log_without_smtp(caplog) -> None:
    from app.core.jobs import LoginCodeMail
    from app.worker import send_login_code

    with caplog.at_level(logging.WARNING, logger="orbit.worker"):
        await send_login_code({}, LoginCodeMail("dev@example.org", "123456", "abc"))

    assert "login code for dev@example.org" in caplog.text


async def test_login_code_mail_fails_loudly_in_production_without_smtp(monkeypatch) -> None:
    from app import worker as worker_module
    from app.core.jobs import LoginCodeMail
    from app.worker import send_login_code

    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "smtp_host", "")
    reported: list[tuple] = []

    async def fake_sync_error(*args, **_kwargs) -> None:
        reported.append(args)

    monkeypatch.setattr(worker_module, "sync_error", fake_sync_error)

    with pytest.raises(RuntimeError):
        await send_login_code({}, LoginCodeMail("dev@example.org", "123456", "abc"))

    assert reported, "production without SMTP must record an error"


async def test_guest_pages_are_noindex(browser: httpx.AsyncClient) -> None:
    for path in ("/t/some-token", "/p/some-token"):
        response = await browser.get(path)
        assert response.status_code == 200
        assert response.headers["X-Robots-Tag"] == "noindex, nofollow"


async def test_login_code_mail_keeps_secrets_out_of_the_repr() -> None:
    from app.core.jobs import LoginCodeMail

    mail = LoginCodeMail("dev@example.org", "123456", "abc")
    assert "123456" not in repr(mail)
    assert "abc" not in repr(mail)
