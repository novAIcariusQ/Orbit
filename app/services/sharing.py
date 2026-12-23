"""Guest links. Owner: DevOps/Security. The task itself comes from Backlog."""

from __future__ import annotations

import uuid

from app.api.errors import not_implemented
from app.api.schemas.sharing import GuestTask, ShareLink, ShareLinkCreate, ShareLinkCreated
from app.services.auth import CurrentUser
from app.services.base import Service


class SharingService(Service):
    async def create(
        self, user: CurrentUser, task_id: uuid.UUID, data: ShareLinkCreate
    ) -> ShareLinkCreated:
        """At least 128 random bits; store the SHA-256 only, return the token once."""
        raise not_implemented("SharingService.create")

    async def list_for_task(self, task_id: uuid.UUID) -> list[ShareLink]:
        """Active links only: neither revoked nor expired."""
        raise not_implemented("SharingService.list_for_task")

    async def list_active(self) -> list[ShareLink]:
        raise not_implemented("SharingService.list_active")

    async def revoke(self, user: CurrentUser, link_id: uuid.UUID) -> None:
        """Admins revoke any link, members only their own: ApiError(403, "forbidden", ...)."""
        raise not_implemented("SharingService.revoke")

    async def open_task(self, token: str) -> GuestTask:
        """Count a view and return the task.

        Unknown, expired and revoked links all raise ApiError(404, "link_invalid", ...),
        so the answer never tells which one it was.
        """
        raise not_implemented("SharingService.open_task")
