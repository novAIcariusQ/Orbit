#!/usr/bin/env python
"""Measure API response times against a seeded backlog.

    python scripts/measure_backlog.py --base-url http://127.0.0.1:8000 --runs 5

Creates the administrator account if it does not exist, signs in, then times the
list, filters, search and card endpoints. Prints p50 / p95 / max per endpoint.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

import httpx
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import get_settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402
from app.security.password import hash_password  # noqa: E402

DEFAULT_PASSWORD = "orbit-admin-pw"


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round((len(ordered) - 1) * fraction)))
    return ordered[index]


def _report(name: str, values: list[float]) -> None:
    values_ms = [value * 1000 for value in values]
    print(
        f"{name:24} p50={_percentile(values_ms, 0.5):7.1f}ms "
        f"p95={_percentile(values_ms, 0.95):7.1f}ms "
        f"max={max(values_ms):7.1f}ms  (n={len(values)})"
    )


async def _ensure_admin() -> None:
    async with SessionLocal() as session:
        admin = await session.scalar(select(User).where(User.login == "admin"))
        if admin is None:
            session.add(
                User(
                    login="admin",
                    email="admin@example.org",
                    role="admin",
                    password_hash=hash_password(DEFAULT_PASSWORD),
                    locale="en",
                )
            )
            await session.commit()


async def _signed_in(base_url: str) -> httpx.AsyncClient:
    client = httpx.AsyncClient(base_url=base_url, headers={"X-Orbit-Request": "1"})
    response = await client.post(
        "/api/auth/admin/login",
        json={"login": "admin", "password": DEFAULT_PASSWORD},
    )
    if response.status_code != 204:
        raise SystemExit(f"sign-in failed: {response.status_code} {response.text}")
    return client


async def _timed(client: httpx.AsyncClient, method: str, path: str, runs: int) -> list[float]:
    values: list[float] = []
    for _ in range(runs):
        response = await client.request(method, path)
        if response.status_code >= 400:
            raise SystemExit(f"{method} {path} -> {response.status_code}")
        values.append(response.elapsed.total_seconds())
    return values


async def measure(base_url: str, runs: int) -> None:
    await _ensure_admin()
    client = await _signed_in(base_url)
    try:
        tasks = (await client.get("/api/tasks", params={"page": 1, "page_size": 50})).json()
        total = tasks["total"]
        first_id = tasks["items"][0]["id"] if tasks["items"] else str(uuid.uuid4())
        mid_page = max(1, total // 2 // 50)
        print(f"total tasks: {total}")
        print(f"runs per endpoint: {runs}\n")

        _report(
            "list first page",
            await _timed(client, "GET", "/api/tasks?page=1&page_size=50", runs),
        )
        _report(
            "list deep page",
            await _timed(client, "GET", f"/api/tasks?page={mid_page}&page_size=50", runs),
        )
        _report("filters", await _timed(client, "GET", "/api/backlog/filters", runs))
        _report("search", await _timed(client, "GET", "/api/tasks?q=roadmap", runs))
        _report("card", await _timed(client, "GET", f"/api/tasks/{first_id}", runs))
        _report("people", await _timed(client, "GET", "/api/people?page=1&page_size=50", runs))
    finally:
        await client.aclose()


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Measure backlog API response times")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    args = parser.parse_args()
    if settings.is_production:
        raise SystemExit("refusing to measure against a production database")
    asyncio.run(measure(args.base_url, args.runs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
