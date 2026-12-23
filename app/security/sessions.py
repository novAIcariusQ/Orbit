"""Server-side sessions in Redis.

The session contract (docs/session-contract.md): the cookie holds only a random
session id; the state lives in Redis under two keys:

* `orbit:session:<id>` - JSON `{"user_id", "role", "locale"}`;
* `orbit:user:<user_id>:sessions` - a set of that user's session ids, so every
  session can be revoked at once when the account is disabled.

A signed cookie alone cannot satisfy "disabling an account ends its sessions",
which is why the state is server-side and revocable.
"""

from __future__ import annotations

import json
import uuid

from app.core.config import get_settings
from app.core.redis import redis_client

SESSION_PREFIX = "orbit:session:"
USER_SESSIONS_PREFIX = "orbit:user:"

_MEMBER_TTL_SECONDS = 14 * 24 * 60 * 60
_ADMIN_TTL_SECONDS = 12 * 60 * 60


def _session_key(session_id: str) -> str:
    return f"{SESSION_PREFIX}{session_id}"


def _user_sessions_key(user_id: uuid.UUID) -> str:
    return f"{USER_SESSIONS_PREFIX}{user_id}:sessions"


def ttl_seconds(is_admin: bool) -> int:
    settings = get_settings()
    if is_admin:
        return settings.admin_session_ttl_hours * 60 * 60
    return settings.session_ttl_days * 24 * 60 * 60


async def create_session(session_id: str, user_id: uuid.UUID, role: str, locale: str) -> None:
    is_admin = role == "admin"
    value = json.dumps({"user_id": str(user_id), "role": role, "locale": locale})
    pipe = redis_client.pipeline()
    pipe.set(_session_key(session_id), value, ex=ttl_seconds(is_admin))
    pipe.sadd(_user_sessions_key(user_id), session_id)
    pipe.expire(_user_sessions_key(user_id), ttl_seconds(is_admin))
    await pipe.execute()


async def read_session(session_id: str) -> uuid.UUID | None:
    """The user id behind a session id; None when unknown or expired."""
    raw = await redis_client.get(_session_key(session_id))
    if raw is None:
        return None
    try:
        user_id = json.loads(raw)["user_id"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return None
    return uuid.UUID(user_id)


async def revoke_session(session_id: str, user_id: uuid.UUID) -> None:
    pipe = redis_client.pipeline()
    pipe.delete(_session_key(session_id))
    pipe.srem(_user_sessions_key(user_id), session_id)
    await pipe.execute()


async def revoke_all_for_user(user_id: uuid.UUID) -> None:
    """End every session of one account, used when an account is disabled or removed."""
    key = _user_sessions_key(user_id)
    session_ids = await redis_client.smembers(key)
    if session_ids:
        await redis_client.delete(*[_session_key(sid) for sid in session_ids])
    await redis_client.delete(key)
