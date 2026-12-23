"""Audit trail helper.

This is one of the two seams agreed with the backend developer: every module that
changes data calls `write_audit_log(...)` so the journal stays complete without
each module knowing how the table looks.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog


async def write_audit_log(
    session: AsyncSession,
    *,
    entity: str,
    entity_id: str | uuid.UUID | int,
    action: str,
    actor_id: uuid.UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> AuditLog:
    """Append one entry to the audit journal.

    The caller keeps control of the transaction: the row is flushed, not
    committed, so a rolled-back change never leaves a stray audit entry.
    """
    entry = AuditLog(
        actor_id=actor_id,
        entity=entity,
        entity_id=str(entity_id),
        action=action,
        before=before,
        after=after,
    )
    session.add(entry)
    await session.flush()
    return entry
