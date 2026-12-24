"""Who may call what (section 2 of the specification), on the in-memory services."""

from __future__ import annotations

import inspect
import re
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.routing import APIRoute

from app.api.deps import CSRF_HEADER
from app.main import app
from devserver.app import MODULES, use_dev_services
from devserver.auth import CODE

# Everything a visitor without an account can reach.
PUBLIC = {
    ("GET", "/api/session"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/auth/github/start"),
    ("GET", "/api/auth/github/callback"),
    ("POST", "/api/auth/email/request"),
    ("POST", "/api/auth/email/verify"),
    ("POST", "/api/auth/admin/login"),
    ("GET", "/api/guest/tasks/{token}"),
    ("GET", "/api/proposals/form"),
    ("POST", "/api/proposals"),
    ("GET", "/api/proposals/status/{token}"),
}
# Members see People and the graph but change neither.
MEMBER_READS = {
    ("GET", "/api/people"),
    ("GET", "/api/people/assignable"),
    ("GET", "/api/people/departments"),
    ("GET", "/api/people/{person_id}"),
    ("GET", "/api/graph"),
    ("GET", "/api/graph/relation-types"),
}
MEMBER_PREFIXES = ("/api/session", "/api/backlog", "/api/tasks", "/api/repositories")
MEMBER_PREFIXES += ("/api/project-items", "/api/projects", "/api/share-links/{link_id}")

ROUTES = sorted(
    (method, route.path)
    for route in app.routes
    if isinstance(route, APIRoute)
    and route.path.startswith("/api/")
    and not route.path.startswith("/api/webhooks/")
    for method in route.methods
)


def allowed_role(method: str, path: str) -> str:
    if (method, path) in PUBLIC:
        return "guest"
    if (method, path) in MEMBER_READS or path.startswith(MEMBER_PREFIXES):
        return "member"
    return "admin"


@pytest.fixture(scope="module", autouse=True)
def dev_services():
    use_dev_services(app)
    yield
    app.dependency_overrides.clear()


@pytest.fixture
async def browser():
    """A client that behaves like our pages: keeps cookies, sends the CSRF header."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://orbit.test", headers={CSRF_HEADER: "1"}
    ) as client:
        yield client


async def sign_in(browser: httpx.AsyncClient, role: str) -> None:
    if role == "member":
        data = {"email": "helena.dias@example.org", "code": CODE}
        response = await browser.post("/api/auth/email/verify", json=data)
    else:
        data = {"login": "admin", "password": "orbit-dev-admin"}
        response = await browser.post("/api/auth/admin/login", json=data)
    assert response.status_code == 204


async def call(browser: httpx.AsyncClient, method: str, path: str) -> httpx.Response:
    return await browser.request(method, re.sub(r"\{\w+\}", str(uuid.uuid4()), path))


async def first_task_id(browser: httpx.AsyncClient) -> str:
    return (await browser.get("/api/tasks?page_size=1")).json()["items"][0]["id"]


@pytest.mark.parametrize(("method", "path"), [r for r in ROUTES if allowed_role(*r) != "guest"])
async def test_guest_is_asked_to_sign_in(browser, method: str, path: str) -> None:
    assert (await call(browser, method, path)).status_code == 401


async def test_member_is_refused_on_every_admin_route(browser) -> None:
    await sign_in(browser, "member")

    answers = {
        (method, path): (await call(browser, method, path)).status_code
        for method, path in ROUTES
        if allowed_role(method, path) == "admin"
    }

    assert {route for route, status in answers.items() if status != 403} == set()


async def test_member_is_not_refused_on_member_routes(browser) -> None:
    await sign_in(browser, "member")

    refused = [
        (method, path)
        for method, path in ROUTES
        if allowed_role(method, path) == "member"
        and (await call(browser, method, path)).status_code in (401, 403)
    ]

    assert refused == []


async def test_change_without_the_csrf_header_is_refused(browser) -> None:
    await sign_in(browser, "admin")
    del browser.headers[CSRF_HEADER]

    response = await browser.post("/api/admin/github/sync")

    assert response.json()["code"] == "csrf_failed"


async def test_disabling_an_account_ends_its_sessions(browser) -> None:
    await sign_in(browser, "member")
    member_id = (await browser.get("/api/session")).json()["user"]["id"]
    member_cookies = dict(browser.cookies)
    await sign_in(browser, "admin")

    await browser.patch(f"/api/admin/accounts/{member_id}", json={"is_active": False})
    browser.cookies = member_cookies
    after = (await browser.get("/api/session")).json()

    await sign_in(browser, "admin")
    await browser.patch(f"/api/admin/accounts/{member_id}", json={"is_active": True})
    assert after == {"user": None}


@pytest.mark.parametrize("target", ["https://evil.example", "//evil.example", "/\\evil.example"])
async def test_sign_in_never_redirects_to_another_site(browser, target: str) -> None:
    start = await browser.get("/api/auth/github/start", params={"next": target})
    done = await browser.get(start.headers["location"])

    assert done.headers["location"] == "/backlog"


async def test_guest_link_stops_working_after_expiry_and_revocation(browser) -> None:
    await sign_in(browser, "member")
    links = f"/api/tasks/{await first_task_id(browser)}/share-links"
    expired = {"expires_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()}
    old = (await browser.post(links, json=expired)).json()
    live = (await browser.post(links, json={})).json()

    opened = await browser.get(f"/api/guest/tasks/{live['token']}")
    await browser.delete(f"/api/share-links/{live['id']}")
    revoked = await browser.get(f"/api/guest/tasks/{live['token']}")
    too_late = await browser.get(f"/api/guest/tasks/{old['token']}")

    assert opened.json()["comments"] is None  # the link was made without comments
    assert revoked.status_code == 404
    assert revoked.json() == too_late.json()  # the reason must not leak


async def test_stale_edit_returns_the_fresh_task_and_changes_nothing(browser) -> None:
    await sign_in(browser, "member")
    task_id = await first_task_id(browser)
    stale = {"title": "Mine", "expected_updated_at": "2020-01-01T00:00:00Z"}

    response = await browser.patch(f"/api/tasks/{task_id}", json=stale)
    fresh = (await browser.get(f"/api/tasks/{task_id}")).json()

    assert response.status_code == 409
    assert response.json()["current"] == fresh
    assert fresh["title"] != "Mine"


async def test_project_field_is_saved_only_over_the_value_the_user_saw(browser) -> None:
    await sign_in(browser, "member")
    project = (await browser.get("/api/backlog/filters")).json()["projects"][0]
    board = (await browser.get(f"/api/projects/{project['id']}/board")).json()
    field_id = board["status_field_id"]
    chosen, stale, current = board["columns"][-3:]
    # A title in brackets asks the dev server for a special answer.
    card = next(row for row in current["cards"]["items"] if not row["title"].startswith("["))

    async def move(expected: dict) -> httpx.Response:
        edit = {"value": chosen["option_id"], "expected_value": expected["option_id"]}
        path = f"/api/project-items/{card['item_id']}"
        return await browser.patch(path, json={"field_id": field_id, **edit})

    refused = await move(stale)
    fresh = (await browser.get(f"/api/tasks/{card['id']}")).json()
    applied = await move(current)
    repeated = await move(stale)

    assert refused.status_code == 409
    assert refused.json()["current"] == fresh
    assert fresh["project_items"][0]["values"][field_id] == current["option_id"]
    assert applied.json()["values"][field_id] == chosen["option_id"]
    assert repeated.status_code == 200  # GitHub holds the new value already


async def test_second_of_two_decisions_is_refused_and_creates_no_task(browser) -> None:
    await sign_in(browser, "admin")
    queue = (await browser.get("/api/proposals", params={"status": "new"})).json()["items"]
    proposal = next(row for row in queue if row["type"] == "task")
    repository = (await browser.get("/api/backlog/filters")).json()["repositories"][0]

    async def approve(title: str) -> httpx.Response:
        task = {"repository_id": repository["id"], "title": title}
        decision = {"expected_status": "new", "to_status": "approved", "task": task}
        return await browser.post(f"/api/proposals/{proposal['id']}/decision", json=decision)

    first = await approve("Written by the first admin")
    second = await approve("Written by the second admin")
    found = (await browser.get("/api/tasks", params={"q": "second admin"})).json()

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["current"] == first.json()
    assert found["total"] == 0


async def test_audit_period_includes_its_start_and_excludes_its_end(browser) -> None:
    await sign_in(browser, "admin")
    await browser.post("/api/people", json={"name": "Period Person"})
    entry = (await browser.get("/api/admin/audit?page_size=1")).json()["items"][0]

    async def is_found(**period: str) -> bool:
        page = (await browser.get("/api/admin/audit", params=period)).json()
        return entry in page["items"]

    assert await is_found(created_from=entry["created_at"])
    assert not await is_found(created_before=entry["created_at"])


async def test_audit_period_without_a_time_zone_is_refused(browser) -> None:
    await sign_in(browser, "admin")

    response = await browser.get("/api/admin/audit?created_from=2026-12-23T00:00:00")

    assert response.status_code == 422


async def test_audit_names_an_object_that_is_gone(browser) -> None:
    await sign_in(browser, "admin")
    person = (await browser.post("/api/people", json={"name": "Short Stay"})).json()
    await browser.delete(f"/api/people/{person['id']}")

    entries = (await browser.get("/api/admin/audit?entity=person")).json()["items"]

    labels = [row["entity_label"] for row in entries if row["entity_id"] == person["id"]]
    assert labels == ["Short Stay", "Short Stay"]


def test_dev_services_implement_every_method() -> None:
    """A method left out would answer 501 on the dev server."""
    missing = [
        f"{contract.__name__}.{name}"
        for contract in MODULES.values()
        for name, _ in inspect.getmembers(contract, inspect.isfunction)
        if not name.startswith("_")
        and getattr(type(app.dependency_overrides[contract]()), name) is getattr(contract, name)
    ]

    assert missing == []
