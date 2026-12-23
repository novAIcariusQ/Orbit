"""The allowlist and the audit journal. Owner: DevOps/Security."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from app.api.errors import not_implemented
from app.api.schemas.admin import Account, AccountCreate, AuditEntry, AuditQuery
from app.api.schemas.common import Page
from app.services.auth import CurrentUser
from app.services.base import Service


class AccessService(Service):
    async def list_accounts(self) -> list[Account]:
        raise not_implemented("AccessService.list_accounts")

    async def allow(self, admin: CurrentUser, data: AccountCreate) -> Account:
        """Raise ApiError(409, "already_exists", ...) for a known login or address."""
        raise not_implemented("AccessService.allow")

    async def set_active(
        self, admin: CurrentUser, account_id: uuid.UUID, is_active: bool
    ) -> Account:
        """Disabling ends every session of the account at once.

        Raise ApiError(409, "own_account", ...) when admins target themselves.
        """
        raise not_implemented("AccessService.set_active")

    async def remove(self, admin: CurrentUser, account_id: uuid.UUID) -> None:
        """Same rule about the admin's own account as in `set_active`."""
        raise not_implemented("AccessService.remove")


class AuditService(Service):
    async def list_entries(self, query: AuditQuery) -> Page[AuditEntry]:
        """Newest first."""
        raise not_implemented("AuditService.list_entries")

    async def entity_names(self) -> list[str]:
        """Distinct `entity` values, for the filter."""
        raise not_implemented("AuditService.entity_names")

    async def export_entries(self, query: AuditQuery) -> AsyncIterator[AuditEntry]:
        """Every matching entry, paging ignored. The route formats the CSV."""
        raise not_implemented("AuditService.export_entries")
        yield  # makes this an async generator, as the real one will be
