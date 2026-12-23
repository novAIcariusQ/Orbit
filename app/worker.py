"""Background worker (ARQ): webhooks, the 15-minute GitHub sync, retries."""

from __future__ import annotations

from typing import Any

from arq.connections import RedisSettings

from app.core.config import get_settings


async def ping(ctx: dict[str, Any]) -> str:
    """Simplest job: proves the worker started and can reach Redis."""
    return "pong"


def _redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(get_settings().redis_url)


class WorkerSettings:
    functions = [ping]
    redis_settings = _redis_settings()
    max_jobs = 10
    job_timeout = 300
    keep_result = 3600
