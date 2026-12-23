"""Building blocks shared by every module."""

from __future__ import annotations

import hashlib
import uuid
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NAME_KEY_LENGTH = 12

T = TypeVar("T")


class ApiModel(BaseModel):
    """Response model. `from_attributes` lets services return ORM rows directly."""

    model_config = ConfigDict(from_attributes=True)


class ApiInput(BaseModel):
    """Request model. Unknown fields are rejected so typos never pass silently."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Page(ApiModel, Generic[T]):  # noqa: UP046 - Python 3.11 has no PEP 695
    items: list[T]
    total: int = Field(description="Number of rows matching the filters, not the page size")
    page: int
    page_size: int


class PageQuery(ApiInput):
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=100)


class NamedOption(ApiModel):
    """A filter option. The browser sends `key` back and never the name.

    Names come from GitHub and may contain Cyrillic, which the server-side guard
    rejects in a query string. A key is always plain ASCII.
    """

    key: str
    name: str


class PersonRef(ApiModel):
    """The short form of a person, used wherever an assignee or an author is shown."""

    id: uuid.UUID
    name: str
    github_login: str | None = None
    avatar_url: str | None = None


ShortText = Annotated[str, StringConstraints(min_length=1, max_length=120)]


def name_key(name: str) -> str:
    """ASCII filter key for a label, milestone or status name (case-insensitive)."""
    return hashlib.sha256(name.strip().lower().encode()).hexdigest()[:NAME_KEY_LENGTH]
