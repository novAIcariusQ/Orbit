"""Tasks, comments, project fields and the board."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.api.schemas.common import ApiInput, ApiModel, NamedOption, Page, PageQuery, PersonRef

TITLE_MAX = 256
BODY_MAX = 65536

TaskState = Literal["open", "closed"]
FieldType = Literal["single_select", "iteration", "date", "number", "text"]


class OrganizationRef(ApiModel):
    id: uuid.UUID
    login: str


class RepositoryRef(ApiModel):
    id: uuid.UUID
    name: str
    organization_id: uuid.UUID


class FieldOption(ApiModel):
    id: str
    name: str


class ProjectField(ApiModel):
    id: str = Field(description="GitHub node id of the field")
    name: str
    type: FieldType
    options: list[FieldOption] = Field([], description="Filled for single_select and iteration")


class ProjectRef(ApiModel):
    id: uuid.UUID
    title: str
    organization_id: uuid.UUID


class Label(ApiModel):
    id: uuid.UUID
    name: str
    color: str | None = Field(None, description="Six hex digits, as GitHub sends them")


class Milestone(ApiModel):
    id: uuid.UUID
    title: str


class BacklogFilters(ApiModel):
    """Everything the filter panel needs, in one request."""

    organizations: list[OrganizationRef]
    repositories: list[RepositoryRef]
    projects: list[ProjectRef]
    statuses: list[NamedOption]
    labels: list[NamedOption]
    milestones: list[NamedOption]


class RepositoryOptions(ApiModel):
    """What can be set on a task of one repository."""

    labels: list[Label]
    milestones: list[Milestone]


class TaskQuery(PageQuery):
    q: str | None = Field(None, max_length=200, description="Full-text search")
    org: list[uuid.UUID] = []
    repo: list[uuid.UUID] = []
    project: list[uuid.UUID] = []
    status: list[str] = Field([], description="NamedOption keys")
    label: list[str] = Field([], description="NamedOption keys; a task must carry all of them")
    milestone: list[str] = Field([], description="NamedOption keys")
    assignee: list[uuid.UUID] = Field([], description="Person ids, with or without GitHub")
    state: Literal["open", "closed", "all"] = "open"
    sort: Literal["updated", "created", "title", "number"] = "updated"
    order: Literal["asc", "desc"] = "desc"


class TaskSummary(ApiModel):
    id: uuid.UUID
    kind: Literal["issue", "draft"] = Field(description="A draft lives only in a project")
    number: int | None = Field(description="Null for a draft")
    title: str
    state: TaskState
    organization: OrganizationRef
    repository: RepositoryRef | None = Field(description="Null for a draft")
    labels: list[Label]
    assignees: list[PersonRef]
    milestone: Milestone | None
    status: str | None = Field(description="Status in the first project, for the list")
    comments_count: int
    created_at: datetime
    updated_at: datetime


# Dates travel as ISO strings (2026-12-23).
FieldValue = str | float | None


class ProjectItem(ApiModel):
    """The task inside one project, together with its custom fields."""

    id: uuid.UUID
    project: ProjectRef
    fields: list[ProjectField]
    values: dict[str, FieldValue] = Field(
        description="Field id to value. For single_select and iteration it is the option id"
    )


class TaskDetail(TaskSummary):
    body: str = Field(description="Raw Markdown. The browser renders and sanitises it")
    author: str | None
    github_url: str | None
    project_items: list[ProjectItem]


class TaskCreate(ApiInput):
    repository_id: uuid.UUID
    title: str = Field(min_length=1, max_length=TITLE_MAX)
    body: str = Field("", max_length=BODY_MAX)
    label_ids: list[uuid.UUID] = []
    assignee_ids: list[uuid.UUID] = Field([], description="Person ids")
    milestone_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None


class TaskUpdate(ApiInput):
    """Only the fields that were sent change: use `model_fields_set`.

    `milestone_id: null` clears the milestone, while a missing key leaves it alone.
    """

    expected_updated_at: datetime = Field(description="`updated_at` the user was looking at")
    title: str | None = Field(None, min_length=1, max_length=TITLE_MAX)
    body: str | None = Field(None, max_length=BODY_MAX)
    state: TaskState | None = None
    label_ids: list[uuid.UUID] | None = None
    assignee_ids: list[uuid.UUID] | None = None
    milestone_id: uuid.UUID | None = None


class ProjectItemCreate(ApiInput):
    project_id: uuid.UUID


class ProjectItemUpdate(ApiInput):
    field_id: str
    value: FieldValue = Field(description="Null clears the field")
    # Spaces stay: a trimmed copy would never equal the value in GitHub.
    expected_value: Annotated[str, StringConstraints(strip_whitespace=False)] | float | None = (
        Field(description="The value the user was looking at, null when the field was empty")
    )


class Comment(ApiModel):
    id: uuid.UUID
    author: str
    avatar_url: str | None = None
    body: str
    created_at: datetime


class CommentCreate(ApiInput):
    body: str = Field(min_length=1, max_length=BODY_MAX)


class TaskEvent(ApiModel):
    id: str
    actor: str | None = Field(description="Null when the platform acted on its own")
    field: str = Field(description="title, body, state, labels, assignees, milestone, status...")
    before: str | None
    after: str | None
    created_at: datetime


class BoardCard(TaskSummary):
    item_id: uuid.UUID = Field(description="Id for PATCH /api/project-items/{item_id}")


class BoardColumn(ApiModel):
    option_id: str | None = Field(description="Status option id; null collects cards without one")
    name: str | None
    cards: Page[BoardCard]


class Board(ApiModel):
    project: ProjectRef
    status_field_id: str
    columns: list[BoardColumn]


class ColumnQuery(PageQuery):
    option_id: str | None = Field(None, description="Leave out for cards without a status")
