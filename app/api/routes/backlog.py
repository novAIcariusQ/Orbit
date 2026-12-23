"""Tasks, comments, projects and the board."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Member
from app.api.schemas.backlog import (
    BacklogFilters,
    Board,
    BoardCard,
    ColumnQuery,
    Comment,
    CommentCreate,
    ProjectItem,
    ProjectItemCreate,
    ProjectItemUpdate,
    RepositoryOptions,
    TaskCreate,
    TaskDetail,
    TaskEvent,
    TaskQuery,
    TaskSummary,
    TaskUpdate,
)
from app.api.schemas.common import Page
from app.services.backlog import BacklogService

router = APIRouter(tags=["backlog"])
Service = Annotated[BacklogService, Depends()]


@router.get("/backlog/filters", response_model=BacklogFilters)
async def read_filters(_: Member, backlog: Service) -> BacklogFilters:
    return await backlog.filters()


@router.get("/repositories/{repository_id}/options", response_model=RepositoryOptions)
async def read_repository_options(
    repository_id: uuid.UUID, _: Member, backlog: Service
) -> RepositoryOptions:
    return await backlog.repository_options(repository_id)


@router.get("/tasks", response_model=Page[TaskSummary])
async def list_tasks(
    query: Annotated[TaskQuery, Query()], _: Member, backlog: Service
) -> Page[TaskSummary]:
    return await backlog.list_tasks(query)


@router.post("/tasks", response_model=TaskDetail, status_code=201)
async def create_task(data: TaskCreate, user: Member, backlog: Service) -> TaskDetail:
    return await backlog.create_task(user, data)


@router.get("/tasks/{task_id}", response_model=TaskDetail)
async def read_task(task_id: uuid.UUID, _: Member, backlog: Service) -> TaskDetail:
    return await backlog.get_task(task_id)


@router.patch("/tasks/{task_id}", response_model=TaskDetail)
async def update_task(
    task_id: uuid.UUID, data: TaskUpdate, user: Member, backlog: Service
) -> TaskDetail:
    """409 `conflict` carries the fresh task in `current`."""
    return await backlog.update_task(user, task_id, data)


@router.get("/tasks/{task_id}/comments", response_model=list[Comment])
async def list_comments(task_id: uuid.UUID, _: Member, backlog: Service) -> list[Comment]:
    return await backlog.list_comments(task_id)


@router.post("/tasks/{task_id}/comments", response_model=Comment, status_code=201)
async def add_comment(
    task_id: uuid.UUID, data: CommentCreate, user: Member, backlog: Service
) -> Comment:
    return await backlog.add_comment(user, task_id, data)


@router.get("/tasks/{task_id}/history", response_model=list[TaskEvent])
async def read_history(task_id: uuid.UUID, _: Member, backlog: Service) -> list[TaskEvent]:
    return await backlog.history(task_id)


@router.post("/tasks/{task_id}/project-items", response_model=ProjectItem, status_code=201)
async def add_to_project(
    task_id: uuid.UUID, data: ProjectItemCreate, user: Member, backlog: Service
) -> ProjectItem:
    return await backlog.add_to_project(user, task_id, data.project_id)


@router.patch("/project-items/{item_id}", response_model=ProjectItem)
async def update_project_item(
    item_id: uuid.UUID, data: ProjectItemUpdate, user: Member, backlog: Service
) -> ProjectItem:
    return await backlog.update_project_item(user, item_id, data)


@router.delete("/project-items/{item_id}", status_code=204, response_model=None)
async def remove_project_item(item_id: uuid.UUID, user: Member, backlog: Service) -> None:
    await backlog.remove_project_item(user, item_id)


@router.get("/projects/{project_id}/board", response_model=Board)
async def read_board(project_id: uuid.UUID, _: Member, backlog: Service) -> Board:
    return await backlog.board(project_id)


@router.get("/projects/{project_id}/board/column", response_model=Page[BoardCard])
async def read_board_column(
    project_id: uuid.UUID, query: Annotated[ColumnQuery, Query()], _: Member, backlog: Service
) -> Page[BoardCard]:
    return await backlog.board_column(project_id, query)
