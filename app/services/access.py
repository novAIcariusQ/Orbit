"""The allowlist and the audit journal. Owner: DevOps/Security."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from sqlalchemy import func, or_, select

from app.api.errors import ApiError, not_found
from app.api.schemas.admin import Account, AccountCreate, AuditEntry, AuditQuery
from app.api.schemas.common import Page
from app.db.audit import write_audit_log
from app.models.audit_log import AuditLog
from app.models.user import ROLE_MEMBER, User
from app.security import sessions
from app.services.auth import CurrentUser
from app.services.base import Service


class AccessService(Service):
    async def list_accounts(self) -> list[Account]:
        result = await self.session.execute(
            select(User).order_by(User.created_at.desc())
        )
        return [self._account(row) for row in result.scalars()]

    async def allow(self, admin: CurrentUser, data: AccountCreate) -> Account:
        """Raise ApiError(409, "already_exists", ...) for a known login or address."""
        email = data.email.lower() if data.email else None
        same = []
        if data.github_login is not None:
            same.append(func.lower(User.github_login) == data.github_login.lower())
        if email is not None:
            same.append(User.email == email)
        if await self.session.scalar(select(User.id).where(or_(*same)).limit(1)) is not None:
            raise ApiError(409, "already_exists", "Already on the allowlist")

        row = User(
            github_login=data.github_login,
            email=email,
            role=ROLE_MEMBER,
            locale="en",
        )
        self.session.add(row)
        await self.session.flush()
        await write_audit_log(
            self.session,
            entity="user",
            entity_id=row.id,
            action="create",
            entity_label=data.github_login or email,
            actor_id=admin.id,
            after={"github_login": data.github_login, "email": email},
        )
        await self.session.commit()
        return self._account(row)

    async def set_active(
        self, admin: CurrentUser, account_id: uuid.UUID, is_active: bool
    ) -> Account:
        """Disabling ends every session of the account at once.

        Raise ApiError(409, "own_account", ...) when admins target themselves.
        """
        row = await self._other_account(admin, account_id)
        await write_audit_log(
            self.session,
            entity="user",
            entity_id=row.id,
            action="update" if is_active else "disable",
            entity_label=row.github_login or row.email or row.login,
            actor_id=admin.id,
            before={"is_active": row.is_active},
            after={"is_active": is_active},
        )
        row.is_active = is_active
        await self.session.commit()
        if not is_active:
            await sessions.revoke_all_for_user(row.id)
        return self._account(row)

    async def remove(self, admin: CurrentUser, account_id: uuid.UUID) -> None:
        """Same rule about the admin's own account as in `set_active`."""
        row = await self._other_account(admin, account_id)
        label = row.github_login or row.email or row.login
        await self.session.delete(row)
        await write_audit_log(
            self.session,
            entity="user",
            entity_id=account_id,
            action="delete",
            entity_label=label,
            actor_id=admin.id,
            before={"github_login": row.github_login, "email": row.email},
        )
        await self.session.commit()
        await sessions.revoke_all_for_user(account_id)

    async def _other_account(self, admin: CurrentUser, account_id: uuid.UUID) -> User:
        if account_id == admin.id:
            raise ApiError(409, "own_account", "Administrators cannot lock themselves out")
        result = await self.session.execute(select(User).where(User.id == account_id))
        row = result.scalar_one_or_none()
        if row is None:
            raise not_found("Account")
        return row

    @staticmethod
    def _account(row: User) -> Account:
        return Account(
            id=row.id,
            github_login=row.github_login,
            email=row.email,
            role=row.role,
            is_active=row.is_active,
            last_login_at=row.last_login_at,
            created_at=row.created_at,
        )


class AuditService(Service):
    async def list_entries(self, query: AuditQuery) -> Page[AuditEntry]:
        """Newest first."""
        where = self._where(query)
        total = await self.session.scalar(
            select(func.count()).select_from(AuditLog).where(*where)
        )
        result = await self.session.execute(
            select(AuditLog)
            .where(*where)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .offset((query.page - 1) * query.page_size)
            .limit(query.page_size)
        )
        rows = list(result.scalars())
        return Page(
            items=[await self._entry(row) for row in rows],
            total=total or 0,
            page=query.page,
            page_size=query.page_size,
        )

    async def entity_names(self) -> list[str]:
        """Distinct `entity` values, for the filter."""
        result = await self.session.execute(
            select(AuditLog.entity).distinct().order_by(AuditLog.entity)
        )
        return list(result.scalars())

    async def export_entries(self, query: AuditQuery) -> AsyncIterator[AuditEntry]:
        """Every matching entry, paging ignored. The route formats the CSV."""
        result = await self.session.execute(
            select(AuditLog)
            .where(*self._where(query))
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        )
        for row in result.scalars():
            yield await self._entry(row)

    @staticmethod
    def _where(query: AuditQuery) -> list:
        where = []
        if query.actor is not None:
            where.append(AuditLog.actor_id == query.actor)
        if query.entity is not None:
            where.append(AuditLog.entity == query.entity)
        if query.created_from is not None:
            where.append(AuditLog.created_at >= query.created_from)
        if query.created_before is not None:
            where.append(AuditLog.created_at < query.created_before)
        return where

    async def _entry(self, row: AuditLog) -> AuditEntry:
        actor_name = None
        if row.actor_id is not None:
            actor = await self.session.get(User, row.actor_id)
            if actor is not None:
                actor_name = actor.github_login or actor.email or actor.login or "account"
        return AuditEntry(
            id=row.id,
            actor_id=row.actor_id,
            actor_name=actor_name,
            entity=row.entity,
            entity_id=row.entity_id,
            entity_label=row.entity_label,
            action=row.action,
            before=row.before,
            after=row.after,
            created_at=row.created_at,
        )
