"""Access list, GitHub settings and the audit journal."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import AwareDatetime, EmailStr, Field, model_validator

from app.api.schemas.auth import Role
from app.api.schemas.common import ApiInput, ApiModel, PageQuery
from app.api.schemas.people import GithubLogin


class Account(ApiModel):
    id: uuid.UUID
    github_login: str | None
    email: str | None
    role: Role
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class AccountCreate(ApiInput):
    github_login: GithubLogin | None = None
    email: EmailStr | None = None

    @model_validator(mode="after")
    def something_to_allow(self) -> AccountCreate:
        if self.github_login is None and self.email is None:
            raise ValueError("github_login or email is required")
        return self


class AccountUpdate(ApiInput):
    is_active: bool = Field(description="False also ends every session of the account")


class GithubSource(ApiModel):
    """A repository or a project that can be left out of the backlog."""

    id: uuid.UUID
    name: str
    is_excluded: bool


class GithubOrganization(ApiModel):
    id: uuid.UUID
    login: str
    webhook_status: Literal["ok", "failing", "never"]
    webhook_last_at: datetime | None
    last_synced_at: datetime | None
    repositories: list[GithubSource]
    projects: list[GithubSource]


class GithubSettings(ApiModel):
    install_url: str | None = Field(description="GitHub App page for adding an organisation")
    sync_running: bool
    organizations: list[GithubOrganization]


class SourceUpdate(ApiInput):
    is_excluded: bool


class SyncError(ApiModel):
    id: uuid.UUID
    source: str = Field(description="Repository, project or webhook the error belongs to")
    message: str
    created_at: datetime


class AuditQuery(PageQuery):
    actor: uuid.UUID | None = None
    entity: str | None = Field(None, max_length=64)
    created_from: AwareDatetime | None = Field(None, description="Inclusive")
    created_before: AwareDatetime | None = Field(None, description="Exclusive")


class AuditEntry(ApiModel):
    id: int
    actor_id: uuid.UUID | None
    actor_name: str | None = Field(description="Null when a guest or the platform acted")
    entity: str
    entity_id: str
    entity_label: str | None = Field(
        description="What people called the object at the time; null in entries without a name"
    )
    action: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    created_at: datetime
