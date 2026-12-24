"""Fixed-window counters for sign-in and e-mail-code rate limits.

Each limit is a Redis key that counts attempts inside one window. The value is a
plain integer with an expiry set on the first write, so a counter that is never
hit again frees itself.
"""

from __future__ import annotations

import hashlib

from app.core.redis import redis_client


def _key(prefix: str, value: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}{digest}"


async def blocked(prefix: str, value: str, limit: int) -> tuple[bool, int]:
    """Whether `value` has reached `limit` attempts, without counting.

    Returns `(blocked, retry_after_seconds)`; the second value is 0 when free.
    """
    raw = await redis_client.get(_key(prefix, value))
    if raw is None or int(raw) < limit:
        return False, 0
    ttl = await redis_client.ttl(_key(prefix, value))
    return True, int(ttl) if ttl and ttl > 0 else 60


async def hit(prefix: str, value: str, limit: int, window_seconds: int) -> tuple[bool, int]:
    """Count one attempt and answer whether the limit is now exceeded.

    The first `limit` attempts pass, the next one is refused with how many seconds
    remain until the window frees up.
    """
    key = _key(prefix, value)
    count = await redis_client.incr(key)
    if count == 1:
        await redis_client.expire(key, window_seconds)
    if count > limit:
        ttl = await redis_client.ttl(key)
        return True, int(ttl) if ttl and ttl > 0 else window_seconds
    return False, 0
