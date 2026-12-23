"""The people directory."""

from __future__ import annotations

import uuid
from typing import Annotated

from pydantic import EmailStr, Field, StringConstraints

from app.api.schemas.backlog import TaskSummary
from app.api.schemas.common import ApiInput, ApiModel, PageQuery, PersonRef, ShortText

Skill = Annotated[str, StringConstraints(min_length=1, max_length=40)]
GithubLogin = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}$")]


class DepartmentRef(ApiModel):
    id: uuid.UUID
    name: str


class Person(PersonRef):
    email: str | None = None
    telegram: str | None = None
    title: str | None = None
    skills: list[str] = []
    departments: list[DepartmentRef] = []
    has_access: bool = Field(description="An active platform account exists")


class PersonRelation(ApiModel):
    """One edge of the org graph, seen from this person."""

    type_name_en: str
    type_name_pt: str
    directed: bool = Field(description="False: `outgoing` says nothing, both sides are equal")
    outgoing: bool
    other_name: str
    other_person_id: uuid.UUID | None = Field(description="Null when it is a department")
    description: str | None = None


class PersonDetail(Person):
    tasks: list[TaskSummary] = Field(description="Open tasks assigned to the person, up to 50")
    relations: list[PersonRelation] = Field(description="Empty until stage 2")


class PeopleQuery(PageQuery):
    q: str | None = Field(None, max_length=200)
    source: str | None = Field(None, pattern="^(github|manual)$")
    department: uuid.UUID | None = None


class PersonCreate(ApiInput):
    name: ShortText
    email: EmailStr | None = None
    telegram: str | None = Field(None, max_length=64)
    title: str | None = Field(None, max_length=120)
    skills: list[Skill] = Field([], max_length=30)
    department_ids: list[uuid.UUID] = []


class PersonUpdate(ApiInput):
    """Only the fields that were sent change."""

    name: ShortText | None = None
    email: EmailStr | None = None
    telegram: str | None = Field(None, max_length=64)
    title: str | None = Field(None, max_length=120)
    skills: list[Skill] | None = Field(None, max_length=30)
    department_ids: list[uuid.UUID] | None = None


class GithubLink(ApiInput):
    github_login: GithubLogin
