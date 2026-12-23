"""Proposals: the public form, the status page and the review queue."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field, model_validator

from app.api.schemas.backlog import TaskCreate
from app.api.schemas.common import ApiInput, ApiModel, PageQuery

ProposalType = Literal["task", "idea", "org_change"]
ProposalState = Literal["new", "on_hold", "declined", "approved"]
COMMENT_REQUIRED = {"on_hold", "declined"}


class ProposalForm(ApiModel):
    form_token: str = Field(description="Signed issue time; proves the form was open for 3 s")


class ProposalCreate(ApiInput):
    type: ProposalType
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=5000)
    author_name: str | None = Field(None, max_length=60)
    author_email: EmailStr | None = None
    form_token: str
    website: str = Field("", description="Honeypot: hidden in the form, must stay empty")


class ProposalCreated(ApiModel):
    status_token: str = Field(description="Opens /p/<token>. Returned once, stored as a hash")


class ProposalReviewPublic(ApiModel):
    to_status: ProposalState
    comment: str | None
    created_at: datetime


class ProposalPublic(ApiModel):
    """What the author sees at /p/<token>. No e-mail and no reviewer names."""

    type: ProposalType
    title: str
    body: str
    status: ProposalState
    created_at: datetime
    reviews: list[ProposalReviewPublic]


class ProposalSummary(ApiModel):
    id: uuid.UUID
    type: ProposalType
    title: str
    status: ProposalState
    author_name: str | None
    created_at: datetime


class ProposalReview(ProposalReviewPublic):
    id: uuid.UUID
    from_status: ProposalState
    admin_name: str


class ProposalDetail(ProposalSummary):
    body: str
    author_email: str | None
    created_task_id: uuid.UUID | None
    reviews: list[ProposalReview] = Field(description="Oldest first")


class ProposalQuery(PageQuery):
    status: ProposalState | None = None
    type: ProposalType | None = None


class ProposalDecision(ApiInput):
    expected_status: ProposalState = Field(description="The status the admin was looking at")
    to_status: Literal["on_hold", "declined", "approved"]
    comment: str | None = Field(None, max_length=2000)
    task: TaskCreate | None = Field(None, description="Required to approve a `task` proposal")

    @model_validator(mode="after")
    def comment_when_not_approved(self) -> ProposalDecision:
        if self.to_status in COMMENT_REQUIRED and not self.comment:
            raise ValueError("comment is required for on_hold and declined")
        return self
