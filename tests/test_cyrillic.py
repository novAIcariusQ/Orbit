"""The server-side Cyrillic ban: HTTP 422 carrying the offending field.

Cyrillic samples are written as escape sequences so that this repository stays
ASCII-only (see scripts/check_no_cyrillic.py).
"""

from __future__ import annotations

import hashlib
import json

import httpx
import pytest
from fastapi import FastAPI, Request

from app.core.text import contains_cyrillic, first_cyrillic_field, first_cyrillic_form_field
from app.middleware.cyrillic import BODY_CHECK_LIMIT, CyrillicGuardMiddleware

CYRILLIC = "\u043f\u0440\u0438\u0432\u0435\u0442"
ACCENTED_LATIN = "S\u00e3o Paulo, \u00e7\u00e3o, \u00e9"


@pytest.fixture
def guarded_app() -> FastAPI:
    api = FastAPI()

    @api.post("/echo")
    async def echo(payload: dict) -> dict:
        return payload

    @api.post("/raw")
    async def raw(request: Request) -> dict:
        body = await request.body()
        return {"size": len(body), "sha256": hashlib.sha256(body).hexdigest()}

    @api.post("/api/webhooks/github")
    async def webhook(payload: dict) -> dict:
        return {"accepted": True, "keys": sorted(payload)}

    api.add_middleware(CyrillicGuardMiddleware, exempt_prefixes=("/api/webhooks",))
    return api


@pytest.fixture
async def guarded_client(guarded_app: FastAPI):
    transport = httpx.ASGITransport(app=guarded_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://orbit.test") as http:
        yield http


def test_contains_cyrillic_detects_only_cyrillic() -> None:
    assert contains_cyrillic(CYRILLIC) is True
    assert contains_cyrillic("hello, world") is False
    assert contains_cyrillic(ACCENTED_LATIN) is False


def test_first_cyrillic_field_walks_nested_structures() -> None:
    payload = {"title": "ok", "fields": [{"name": "fine"}, {"name": CYRILLIC}]}

    assert first_cyrillic_field(payload) == "fields.1.name"
    assert first_cyrillic_field({"title": "ok"}) is None
    assert first_cyrillic_field("just a string") is None
    # A bare scalar has no path; the middleware turns the empty path into "body".
    assert first_cyrillic_field(CYRILLIC) == ""


def test_form_parameters_report_the_plain_name() -> None:
    assert first_cyrillic_form_field({"q": [CYRILLIC]}) == "q"
    assert first_cyrillic_form_field({"q": ["fine"]}) is None


async def test_json_body_with_cyrillic_is_rejected(guarded_client: httpx.AsyncClient) -> None:
    response = await guarded_client.post("/echo", json={"title": CYRILLIC, "body": "ok"})

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "cyrillic_not_allowed"
    assert payload["field"] == "title"


async def test_nested_field_is_named_in_the_error(guarded_client: httpx.AsyncClient) -> None:
    body = {"fields": [{"name": "fine"}, {"name": CYRILLIC}]}

    response = await guarded_client.post("/echo", json=body)

    assert response.json()["field"] == "fields.1.name"


async def test_form_body_with_cyrillic_is_rejected(guarded_client: httpx.AsyncClient) -> None:
    response = await guarded_client.post("/echo", data={"title": CYRILLIC})

    assert response.status_code == 422
    assert response.json()["field"] == "title"


async def test_query_parameter_with_cyrillic_is_rejected(guarded_client: httpx.AsyncClient) -> None:
    response = await guarded_client.get("/echo", params={"q": CYRILLIC})

    assert response.status_code == 422
    assert response.json()["field"] == "q"


async def test_ascii_request_passes(guarded_client: httpx.AsyncClient) -> None:
    response = await guarded_client.post("/echo", json={"title": "hello"})

    assert response.status_code == 200
    assert response.json() == {"title": "hello"}


async def test_latin_accents_are_allowed(guarded_client: httpx.AsyncClient) -> None:
    response = await guarded_client.post("/echo", json={"title": ACCENTED_LATIN})

    assert response.status_code == 200


async def test_bare_string_body_is_reported_as_body(guarded_client: httpx.AsyncClient) -> None:
    response = await guarded_client.post(
        "/echo",
        content=json.dumps(CYRILLIC).encode(),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["field"] == "body"


@pytest.mark.parametrize(
    ("content_type", "encoding"),
    [
        (None, "utf-8"),
        ("application/vnd.github+json", "utf-8"),
        ("application/json", "utf-16"),
    ],
)
async def test_every_json_form_fastapi_accepts_is_guarded(
    guarded_client: httpx.AsyncClient, content_type: str | None, encoding: str
) -> None:
    body = json.dumps({"title": CYRILLIC}, ensure_ascii=False).encode(encoding)
    headers = {"content-type": content_type} if content_type else {}

    response = await guarded_client.post("/echo", content=body, headers=headers)

    assert response.status_code == 422
    assert response.json()["field"] == "title"


async def test_body_too_large_to_inspect_is_refused(guarded_client: httpx.AsyncClient) -> None:
    body = {"padding": "a" * BODY_CHECK_LIMIT, "title": CYRILLIC}

    response = await guarded_client.post("/echo", json=body)

    assert response.status_code == 413


async def test_imported_cyrillic_may_come_back_only_as_the_expected_value(
    guarded_client: httpx.AsyncClient,
) -> None:
    cleaned = {"value": "hello", "expected_value": CYRILLIC}
    typed = {"value": CYRILLIC, "expected_value": CYRILLIC}

    accepted = await guarded_client.post("/echo", json=cleaned)
    refused = await guarded_client.post("/echo", json=typed)

    assert accepted.json() == cleaned
    assert refused.json()["field"] == "value"


async def test_webhook_prefix_is_exempt(guarded_client: httpx.AsyncClient) -> None:
    """GitHub sends real Cyrillic text in issue titles: those payloads must pass."""
    response = await guarded_client.post("/api/webhooks/github", json={"title": CYRILLIC})

    assert response.status_code == 200
    assert response.json() == {"accepted": True, "keys": ["title"]}


async def test_body_reaches_the_handler_untouched(guarded_client: httpx.AsyncClient) -> None:
    """Checking the body must not alter it: webhook signatures are byte-exact."""
    body = json.dumps({"title": "hello", "count": 1}, separators=(",", ":")).encode()

    response = await guarded_client.post(
        "/raw",
        content=body,
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 200
    assert response.json() == {"size": len(body), "sha256": hashlib.sha256(body).hexdigest()}


async def test_real_application_guards_its_endpoints() -> None:
    """The guard is actually wired into the application, not only tested alone."""
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://orbit.test") as http:
        response = await http.get("/healthz", params={"q": CYRILLIC})

    assert response.status_code == 422
