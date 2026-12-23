"""Acceptance tests for the security part of the specification (Role 3).

One test per QA item: administrator brute force and 2FA, session revocation on
deactivation, the Cyrillic guard, proposal anti-spam, and guest links.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
import pyotp
import pytest
from redis.asyncio import Redis
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.schemas.backlog import OrganizationRef, RepositoryRef, TaskDetail
from app.core import redis as redis_module
from app.core.config import get_settings
from app.db import session as db_session
from app.main import app
from app.models.user import User
from app.security import antispam, sessions
from app.security.password import hash_password
from app.services.backlog import BacklogService

CYRILLIC = "\u043f\u0440\u0438\u0432\u0435\u0442"
PASSWORD = "acceptance-test-password"
LOGIN = "/api/auth/admin/login"
RATE_PREFIX = "orbit:proposal:rate:*"


@dataclass(frozen=True)
class Account:
    id: uuid.UUID
    login: str
    password: str


@pytest.fixture
async def database(monkeypatch):
    """A fresh engine for this test: the shared one belongs to another event loop."""
    engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    monkeypatch.setattr(db_session, "engine", engine)
    monkeypatch.setattr(db_session, "SessionLocal", factory)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1 FROM users LIMIT 1"))
    except Exception as error:
        await engine.dispose()
        pytest.skip(f"PostgreSQL is not ready: {error}")
    yield factory
    await engine.dispose()


@pytest.fixture
async def cache(monkeypatch):
    client = Redis.from_url(get_settings().redis_url, decode_responses=True)
    monkeypatch.setattr(redis_module, "redis_client", client)
    monkeypatch.setattr(sessions, "redis_client", client)
    monkeypatch.setattr(antispam, "redis_client", client)
    try:
        await client.ping()
    except Exception as error:
        await client.aclose()
        pytest.skip(f"Redis is not ready: {error}")
    await _clear_rate_limits(client)
    yield client
    await _clear_rate_limits(client)
    await client.aclose()


@pytest.fixture
async def browser():
    clients: list[httpx.AsyncClient] = []

    async def open_browser() -> httpx.AsyncClient:
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://orbit.test",
            headers={"X-Orbit-Request": "1"},
        )
        clients.append(client)
        return client

    yield open_browser

    for client in clients:
        await client.aclose()


@pytest.fixture
async def accounts(database, cache):
    created: list[uuid.UUID] = []

    async def make(
        *,
        role: str = "admin",
        password: str | None = None,
        login: str | None = None,
        totp_secret: str | None = None,
    ) -> Account:
        login = login or f"acceptance-{uuid.uuid4().hex[:10]}"
        async with database() as session:
            user = User(
                login=login,
                email=f"{login}@example.org",
                role=role,
                password_hash=hash_password(password) if password else None,
                totp_secret=totp_secret,
                locale="en",
            )
            session.add(user)
            await session.commit()
            created.append(user.id)
        return Account(id=user.id, login=login, password=password or "")

    yield make

    for user_id in created:
        await _drop_user_sessions(cache, user_id)
    async with database() as session:
        await session.execute(delete(User).where(User.id.in_(created)))
        await session.commit()


@pytest.fixture
async def fake_backlog(database):
    task = _sample_task()
    app.dependency_overrides[BacklogService] = lambda: _FakeBacklog(task)
    yield task
    app.dependency_overrides.pop(BacklogService, None)


async def _clear_rate_limits(client: Redis) -> None:
    keys = await client.keys(RATE_PREFIX)
    if keys:
        await client.delete(*keys)


async def _drop_user_sessions(client: Redis, user_id: uuid.UUID) -> None:
    key = f"orbit:user:{user_id}:sessions"
    session_ids = await client.smembers(key)
    if session_ids:
        await client.delete(*[f"orbit:session:{item}" for item in session_ids])
    await client.delete(key)


async def _sign_in(client: httpx.AsyncClient, account: Account) -> httpx.Response:
    response = await client.post(LOGIN, json={"login": account.login, "password": account.password})
    assert response.status_code == 204, response.text
    return response


def _wrong_totp(secret: str) -> str:
    current = pyotp.TOTP(secret).now()
    return "000000" if current != "000000" else "111111"


class _FakeBacklog:
    def __init__(self, task: TaskDetail) -> None:
        self._task = task

    async def get_task(self, task_id: uuid.UUID) -> TaskDetail:
        return self._task

    async def list_comments(self, task_id: uuid.UUID) -> list:
        return []


def _sample_task() -> TaskDetail:
    organization = OrganizationRef(id=uuid.uuid4(), login="orbit")
    moment = datetime.now(UTC)
    return TaskDetail(
        id=uuid.uuid4(),
        kind="issue",
        number=7,
        title="Acceptance task",
        state="open",
        organization=organization,
        repository=RepositoryRef(
            id=uuid.uuid4(), name="orbit", organization_id=organization.id
        ),
        labels=[],
        assignees=[],
        milestone=None,
        status=None,
        comments_count=0,
        created_at=moment,
        updated_at=moment,
        body="Body of the acceptance task",
        author=None,
        github_url=None,
        project_items=[],
    )


async def test_admin_login_locks_the_account_after_five_failures(browser, accounts) -> None:
    account = await accounts(role="admin", password=PASSWORD)
    client = await browser()

    for _ in range(5):
        response = await client.post(
            LOGIN, json={"login": account.login, "password": "definitely-wrong"}
        )
        assert response.status_code == 401
        assert response.json()["code"] == "bad_credentials"

    locked = await client.post(LOGIN, json={"login": account.login, "password": PASSWORD})
    assert locked.status_code == 429
    assert locked.json()["code"] == "rate_limited"
    assert 0 < locked.json()["retry_after"] <= 15 * 60
    assert int(locked.headers["Retry-After"]) > 0


async def test_a_successful_sign_in_resets_the_failure_counter(browser, accounts) -> None:
    account = await accounts(role="admin", password=PASSWORD)
    client = await browser()

    for _ in range(4):
        response = await client.post(
            LOGIN, json={"login": account.login, "password": "definitely-wrong"}
        )
        assert response.status_code == 401

    await _sign_in(client, account)

    again = await client.post(
        LOGIN, json={"login": account.login, "password": "definitely-wrong"}
    )
    assert again.status_code == 401
    assert again.json()["code"] == "bad_credentials"


async def test_admin_login_asks_for_the_second_factor(browser, accounts) -> None:
    secret = pyotp.random_base32()
    account = await accounts(role="admin", password=PASSWORD, totp_secret=secret)
    client = await browser()

    without_code = await client.post(
        LOGIN, json={"login": account.login, "password": PASSWORD}
    )
    assert without_code.status_code == 401
    assert without_code.json()["code"] == "totp_required"

    wrong = await client.post(
        LOGIN,
        json={"login": account.login, "password": PASSWORD, "totp_code": _wrong_totp(secret)},
    )
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "totp_invalid"

    accepted = await client.post(
        LOGIN,
        json={"login": account.login, "password": PASSWORD, "totp_code": pyotp.TOTP(secret).now()},
    )
    assert accepted.status_code == 204
    assert client.cookies.get(get_settings().session_cookie_name)


async def test_disabling_an_account_revokes_every_session(browser, accounts, cache) -> None:
    admin = await accounts(role="admin", password=PASSWORD)
    victim = await accounts(role="member", password=PASSWORD)

    victim_client = await browser()
    await _sign_in(victim_client, victim)
    assert (await victim_client.get("/api/session")).json()["user"]["id"] == str(victim.id)
    assert await cache.exists(f"orbit:user:{victim.id}:sessions") == 1

    admin_client = await browser()
    await _sign_in(admin_client, admin)

    disabled = await admin_client.patch(
        f"/api/admin/accounts/{victim.id}", json={"is_active": False}
    )
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False

    assert await cache.exists(f"orbit:user:{victim.id}:sessions") == 0
    assert (await victim_client.get("/api/session")).json() == {"user": None}


async def test_a_cyrillic_field_is_refused_with_its_name(browser) -> None:
    client = await browser()

    response = await client.post(
        "/api/proposals",
        json={"type": "idea", "title": CYRILLIC, "body": "A short body", "form_token": "t"},
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "cyrillic_not_allowed"
    assert payload["field"] == "title"


async def test_a_cyrillic_filter_is_refused_with_its_name(browser) -> None:
    client = await browser()

    response = await client.get("/api/session", params={"q": CYRILLIC})

    assert response.status_code == 422
    assert response.json()["field"] == "q"


async def test_a_webhook_body_is_not_inspected(browser) -> None:
    client = await browser()

    response = await client.post("/api/webhooks/github", json={"issue": {"title": CYRILLIC}})

    # The interface answers every leftover address, so the status is 405, not 404.
    # What matters is that the guard let the body through: no 422 and no field name.
    assert response.status_code != 422
    assert "cyrillic_not_allowed" not in response.text


async def test_the_signed_form_token_proves_the_fill_time(browser) -> None:
    client = await browser()

    form = await client.get("/api/proposals/form")
    assert form.status_code == 200
    token = form.json()["form_token"]

    elapsed = antispam.elapsed_since_form_token(token)
    assert elapsed is not None
    assert elapsed < get_settings().proposal_min_fill_seconds

    assert antispam.elapsed_since_form_token(f"{token}x") is None
    assert antispam.elapsed_since_form_token("not-a-token") is None


def test_a_filled_honeypot_marks_the_submission_as_spam() -> None:
    assert antispam.honeypot_filled("http://spam.example") is True
    assert antispam.honeypot_filled("") is False


async def test_the_sixth_proposal_from_one_address_is_refused(cache) -> None:
    limit = get_settings().proposal_rate_limit_per_hour
    address = f"203.0.113.{uuid.uuid4().int % 200}"

    for _ in range(limit):
        allowed, retry_after = await antispam.register_proposal(address)
        assert allowed is True
        assert retry_after == 0

    allowed, retry_after = await antispam.register_proposal(address)
    assert allowed is False
    assert 0 < retry_after <= 3600


async def test_a_guest_link_counts_views_and_stops_after_revocation(
    browser, accounts, fake_backlog
) -> None:
    member = await accounts(role="member", password=PASSWORD)
    client = await browser()
    await _sign_in(client, member)

    created = await client.post(
        f"/api/tasks/{fake_backlog.id}/share-links", json={"show_comments": False}
    )
    assert created.status_code == 201
    link = created.json()
    assert link["views"] == 0

    guest = await browser()
    opened = await guest.get(f"/api/guest/tasks/{link['token']}")
    assert opened.status_code == 200
    assert opened.json()["title"] == fake_backlog.title

    listed = await client.get(f"/api/tasks/{fake_backlog.id}/share-links")
    assert listed.json()[0]["views"] == 1

    revoked = await client.delete(f"/api/share-links/{link['id']}")
    assert revoked.status_code == 204

    gone = await guest.get(f"/api/guest/tasks/{link['token']}")
    assert gone.status_code == 404
    assert gone.json()["code"] == "link_invalid"


async def test_an_expired_guest_link_is_refused(browser, accounts, fake_backlog) -> None:
    member = await accounts(role="member", password=PASSWORD)
    client = await browser()
    await _sign_in(client, member)

    expired_at = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    created = await client.post(
        f"/api/tasks/{fake_backlog.id}/share-links",
        json={"show_comments": False, "expires_at": expired_at},
    )
    assert created.status_code == 201

    guest = await browser()
    response = await guest.get(f"/api/guest/tasks/{created.json()['token']}")

    assert response.status_code == 404
    assert response.json()["code"] == "link_invalid"
