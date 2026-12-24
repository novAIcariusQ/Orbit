"""Shared product queries and representations."""

from __future__ import annotations

import uuid
from typing import Any, TypeVar

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.api.schemas.backlog import ProjectItem as ItemView
from app.api.schemas.backlog import TaskDetail, TaskSummary
from app.api.schemas.common import Page, PageQuery
from app.db.audit import write_audit_log
from app.integrations.github import status_field
from app.models import Project, ProjectItem, Repo, Task, User
from app.services.auth import CurrentUser

T = TypeVar("T")


async def row(session: AsyncSession, model: type[T], row_id: uuid.UUID) -> T:
    result = await session.get(model, row_id)
    if result is None:
        raise not_found(model.__name__)
    return result


async def page_rows(session: AsyncSession, query, page: PageQuery):
    count = await session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    records = await session.scalars(
        query.offset((page.page - 1) * page.page_size).limit(page.page_size),
    )
    return list(records), count or 0


def result_page(items: list[T], total: int, query: PageQuery) -> Page[T]:
    return Page(items=items, total=total, page=query.page, page_size=query.page_size)


def visible_tasks():
    return select(Task).where(
        (Task.repository.has(Repo.is_available.is_(True) & Repo.is_excluded.is_(False)))
        | (
            Task.repo_id.is_(None)
            & Task.project_items.any(ProjectItem.project.has(visible_project()))
        ),
    )


def visible_project():
    return Project.is_available.is_(True) & Project.is_excluded.is_(False)


def project_item(item: ProjectItem) -> ItemView:
    return ItemView(
        id=item.id,
        project=item.project,
        fields=item.project.fields,
        values=item.values,
    )


def task_values(task: Task, only_item: ProjectItem | None = None) -> dict[str, Any]:
    items = [
        item
        for item in task.project_items
        if item.project.is_available and not item.project.is_excluded
    ]
    first = only_item or next(iter(items), None)
    status = status_field(first.project.fields) if first else None
    status_id = first.values.get(status["id"]) if status else None
    status_name = (
        next(
            (option["name"] for option in status["options"] if option["id"] == status_id),
            None,
        )
        if status
        else None
    )
    return {
        "id": task.id,
        "kind": task.kind,
        "number": task.number,
        "title": task.title,
        "state": task.state,
        "organization": task.organization,
        "repository": task.repository,
        "labels": task.labels,
        "assignees": task.assignees,
        "milestone": task.milestone,
        "status": status_name,
        "comments_count": task.comments_count,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
    }


def task_summary(task: Task) -> TaskSummary:
    return TaskSummary(**task_values(task))


def task_detail(task: Task) -> TaskDetail:
    return TaskDetail(
        **task_values(task),
        body=task.body,
        author=task.author,
        github_url=task.github_url,
        project_items=[
            project_item(item)
            for item in task.project_items
            if item.project.is_available and not item.project.is_excluded
        ],
    )


async def actor_name(session: AsyncSession, actor: CurrentUser) -> str:
    account = await session.get(User, actor.id)
    if account is not None and account.login:
        return account.login
    return actor.github_login or actor.email or "Orbit"


async def audit(
    session: AsyncSession,
    actor: CurrentUser | None,
    entity: str,
    record,
    label: str,
    action: str,
    *,
    before=None,
    after=None,
) -> None:
    await session.flush()
    await write_audit_log(
        session,
        actor_id=actor.id if actor else None,
        entity=entity,
        entity_id=record.id,
        entity_label=label,
        action=action,
        before=jsonable_encoder(before),
        after=jsonable_encoder(after),
    )
