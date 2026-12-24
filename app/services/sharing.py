"""Guest links. Owner: DevOps/Security. The task itself comes from Backlog."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ApiError, not_found
from app.api.schemas.sharing import GuestTask, ShareLink, ShareLinkCreate, ShareLinkCreated
from app.db.audit import write_audit_log
from app.db.session import get_session
from app.models.product import Task
from app.models.share_link import ShareLink as ShareLinkRow
from app.models.user import User
from app.security import tokens
from app.services.auth import CurrentUser
from app.services.backlog import BacklogService
from app.services.base import Service


def _now() -> datetime:
    return datetime.now(UTC)


def _account_name(user: CurrentUser) -> str:
    return user.github_login or user.email or "account"


class SharingService(Service):
    def __init__(
        self,
        session: Annotated[AsyncSession, Depends(get_session)],
        backlog: Annotated[BacklogService, Depends()],
    ) -> None:
        super().__init__(session)
        self.backlog = backlog

    async def create(
        self, user: CurrentUser, task_id: uuid.UUID, data: ShareLinkCreate
    ) -> ShareLinkCreated:
        """At least 128 random bits; store the SHA-256 only, return the token once."""
        task = await self.backlog.get_task(task_id)
        token = tokens.random_token(24)
        link = ShareLinkRow(
            token_hash=tokens.sha256_hex(token),
            task_id=task_id,
            created_by=user.id,
            show_comments=data.show_comments,
            expires_at=data.expires_at,
        )
        self.session.add(link)
        await self.session.flush()
        await write_audit_log(
            self.session,
            entity="share_link",
            entity_id=link.id,
            action="create",
            entity_label=task.title,
            actor_id=user.id,
            after={"task": task.title},
        )
        await self.session.commit()
        return ShareLinkCreated(
            id=link.id,
            task_id=task_id,
            task_title=task.title,
            created_by=user.id,
            created_by_name=_account_name(user),
            show_comments=data.show_comments,
            expires_at=data.expires_at,
            created_at=link.created_at,
            views=0,
            token=token,
        )

    async def list_for_task(self, task_id: uuid.UUID) -> list[ShareLink]:
        """Active links only: neither revoked nor expired."""
        task = await self.backlog.get_task(task_id)
        rows = await self._active_rows(task_id)
        return [await self._link(row, task.title) for row in rows]

    async def list_active(self) -> list[ShareLink]:
        """Every active link, also to tasks of excluded repositories: they can be revoked."""
        result = await self.session.execute(
            select(ShareLinkRow, Task.title)
            .join(Task, Task.id == ShareLinkRow.task_id)
            .where(self._active_clause())
            .order_by(ShareLinkRow.created_at.desc())
        )
        return [await self._link(row, title) for row, title in result.all()]

    async def revoke(self, user: CurrentUser, link_id: uuid.UUID) -> None:
        """Admins revoke any link, members only their own: ApiError(403, "forbidden", ...)."""
        result = await self.session.execute(select(ShareLinkRow).where(ShareLinkRow.id == link_id))
        link = result.scalar_one_or_none()
        if link is None:
            raise not_found("Link")
        if not user.is_admin and link.created_by != user.id:
            raise ApiError(403, "forbidden", "Only the author or an administrator")
        link.revoked_at = _now()
        await write_audit_log(
            self.session,
            entity="share_link",
            entity_id=link.id,
            action="revoke",
            actor_id=user.id,
        )
        await self.session.commit()

    async def open_task(self, token: str) -> GuestTask:
        """Count a view and return the task.

        Unknown, expired and revoked links all raise ApiError(404, "link_invalid", ...),
        so the answer never tells which one it was.
        """
        result = await self.session.execute(
            select(ShareLinkRow).where(ShareLinkRow.token_hash == tokens.sha256_hex(token))
        )
        link = result.scalar_one_or_none()
        if link is None or link.revoked_at is not None:
            raise ApiError(404, "link_invalid", "The link does not work")
        if link.expires_at is not None and link.expires_at <= _now():
            raise ApiError(404, "link_invalid", "The link does not work")

        link.views += 1
        await self.session.commit()

        task = await self.backlog.get_task(link.task_id)
        comments = await self.backlog.list_comments(link.task_id) if link.show_comments else None
        return GuestTask(
            title=task.title,
            body=task.body,
            state=task.state,
            status=task.status,
            labels=task.labels,
            assignees=[person.name for person in task.assignees],
            updated_at=task.updated_at,
            comments=comments,
        )

    def _active_clause(self):
        return (ShareLinkRow.revoked_at.is_(None)) & (
            (ShareLinkRow.expires_at.is_(None)) | (ShareLinkRow.expires_at > _now())
        )

    async def _active_rows(self, task_id: uuid.UUID) -> list[ShareLinkRow]:
        result = await self.session.execute(
            select(ShareLinkRow)
            .where(ShareLinkRow.task_id == task_id, self._active_clause())
            .order_by(ShareLinkRow.created_at.desc())
        )
        return list(result.scalars())

    async def _link(self, row: ShareLinkRow, task_title: str) -> ShareLink:
        author = await self.session.get(User, row.created_by)
        if author is None:
            author_name = "deleted account"
        else:
            author_name = author.github_login or author.email or author.login or "account"
        return ShareLink(
            id=row.id,
            task_id=row.task_id,
            task_title=task_title,
            created_by=row.created_by,
            created_by_name=author_name,
            show_comments=row.show_comments,
            expires_at=row.expires_at,
            created_at=row.created_at,
            views=row.views,
        )
