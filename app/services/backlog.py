"""Tasks, comments, projects and the board. Owner: Backend.

Every write goes to GitHub first and reaches the local database only after GitHub
accepted it. Use `github_failed(message)` when it did not and `conflict(current)`
when GitHub no longer holds what the user was looking at.
"""

from __future__ import annotations

import uuid

from app.api.errors import not_implemented
from app.api.schemas.backlog import (
    BacklogFilters,
    Board,
    BoardCard,
    ColumnQuery,
    Comment,
    CommentCreate,
    ProjectItem,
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
from app.services.auth import CurrentUser
from app.services.base import Service


class BacklogService(Service):
    async def filters(self) -> BacklogFilters:
        """Options for the filter panel, without excluded repositories and projects.

        Build `key` with `name_key(name)`: labels of the same name in different
        repositories become one option.
        """
        raise not_implemented("BacklogService.filters")

    async def repository_options(self, repository_id: uuid.UUID) -> RepositoryOptions:
        raise not_implemented("BacklogService.repository_options")

    async def list_tasks(self, query: TaskQuery) -> Page[TaskSummary]:
        """Different filters combine with AND; values inside one filter with OR.

        Labels are the exception: a task must carry every label asked for.
        """
        raise not_implemented("BacklogService.list_tasks")

    async def get_task(self, task_id: uuid.UUID) -> TaskDetail:
        raise not_implemented("BacklogService.get_task")

    async def create_task(self, user: CurrentUser, data: TaskCreate) -> TaskDetail:
        raise not_implemented("BacklogService.create_task")

    async def update_task(
        self, user: CurrentUser, task_id: uuid.UUID, data: TaskUpdate
    ) -> TaskDetail:
        """Touch only `data.model_fields_set`.

        A person without a GitHub login becomes the label `assignee:<slug>`.
        On conflict raise `conflict(current)` with the fresh TaskDetail. To apply
        the edit anyway the browser repeats the request with the new `updated_at`.
        """
        raise not_implemented("BacklogService.update_task")

    async def list_comments(self, task_id: uuid.UUID) -> list[Comment]:
        """Oldest first."""
        raise not_implemented("BacklogService.list_comments")

    async def add_comment(
        self, user: CurrentUser, task_id: uuid.UUID, data: CommentCreate
    ) -> Comment:
        raise not_implemented("BacklogService.add_comment")

    async def history(self, task_id: uuid.UUID) -> list[TaskEvent]:
        """Newest first."""
        raise not_implemented("BacklogService.history")

    async def add_to_project(
        self, user: CurrentUser, task_id: uuid.UUID, project_id: uuid.UUID
    ) -> ProjectItem:
        raise not_implemented("BacklogService.add_to_project")

    async def update_project_item(
        self, user: CurrentUser, item_id: uuid.UUID, data: ProjectItemUpdate
    ) -> ProjectItem:
        """Set one field. The board moves a card with this call on the Status field.

        Read the field from GitHub first. When it holds neither `data.expected_value`
        nor `data.value`, change nothing and raise `conflict(current)` with the fresh
        TaskDetail. `updated_at` cannot tell: a project field does not touch it.
        """
        raise not_implemented("BacklogService.update_project_item")

    async def remove_project_item(self, user: CurrentUser, item_id: uuid.UUID) -> None:
        raise not_implemented("BacklogService.remove_project_item")

    async def board(self, project_id: uuid.UUID) -> Board:
        """Every Status column in project order with its first page of cards.

        The column with `option_id=None` comes first and only when it is not empty.
        """
        raise not_implemented("BacklogService.board")

    async def board_column(self, project_id: uuid.UUID, query: ColumnQuery) -> Page[BoardCard]:
        """The next page of one column, in the same order as `board`."""
        raise not_implemented("BacklogService.board_column")
