"""Smoke tests: the application starts, the service endpoints and OpenAPI respond."""

from __future__ import annotations

import httpx
import pytest


@pytest.fixture
async def client():
    """HTTP client that skips the network: requests go straight into the ASGI app."""
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://orbit.test") as http:
        yield http


async def test_healthz(client: httpx.AsyncClient) -> None:
    response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_openapi_contract_available(client: httpx.AsyncClient) -> None:
    """The frontend works against the shared OpenAPI, so the schema must be served."""
    response = await client.get("/openapi.json")

    assert response.status_code == 200
    assert "paths" in response.json()
