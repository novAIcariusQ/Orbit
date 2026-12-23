"""Guest links and the page a guest sees."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import Field

from app.api.schemas.backlog import Comment, Label, TaskState
from app.api.schemas.common import ApiInput, ApiModel


class ShareLinkCreate(ApiInput):
    expires_at: datetime | None = Field(None, description="Null means no expiry")
    show_comments: bool = False


class ShareLink(ApiModel):
    id: uuid.UUID
    task_id: uuid.UUID
    task_title: str
    created_by: uuid.UUID
    created_by_name: str
    show_comments: bool
    expires_at: datetime | None
    created_at: datetime
    views: int


class ShareLinkCreated(ShareLink):
    token: str = Field(description="Opens /t/<token>. Returned once, stored as a hash")


class GuestTask(ApiModel):
    """One task, and nothing that would lead to another one."""

    title: str
    body: str
    state: TaskState
    status: str | None
    labels: list[Label]
    assignees: list[str] = Field(description="Names only")
    updated_at: datetime
    comments: list[Comment] | None = Field(description="Null when the link hides comments")
