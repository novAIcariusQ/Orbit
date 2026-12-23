"""Redis: background queue, cache, rate-limit counters.

One client per process, connected lazily.
"""

from __future__ import annotations

from redis.asyncio import Redis

from app.core.config import get_settings

settings = get_settings()

redis_client: Redis = Redis.from_url(settings.redis_url, decode_responses=True)


async def ping_redis() -> bool:
    """Availability check used by /readyz and the CLI."""
    try:
        return bool(await redis_client.ping())
    except Exception:
        return False
