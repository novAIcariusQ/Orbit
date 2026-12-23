"""The people directory. Owner: Backend."""

from __future__ import annotations

import uuid

from app.api.errors import not_implemented
from app.api.schemas.common import Page, PersonRef
from app.api.schemas.people import (
    DepartmentRef,
    PeopleQuery,
    Person,
    PersonCreate,
    PersonDetail,
    PersonUpdate,
)
from app.services.auth import CurrentUser
from app.services.base import Service


class PeopleService(Service):
    async def list_people(self, query: PeopleQuery) -> Page[Person]:
        """Ordered by name. `q` searches name, GitHub login, title and skills."""
        raise not_implemented("PeopleService.list_people")

    async def assignable(self, q: str | None) -> list[PersonRef]:
        """Up to 20 best matches for the assignee picker."""
        raise not_implemented("PeopleService.assignable")

    async def departments(self) -> list[DepartmentRef]:
        """Options for the filter and the person form. Empty until stage 2."""
        raise not_implemented("PeopleService.departments")

    async def get_person(self, person_id: uuid.UUID) -> PersonDetail:
        raise not_implemented("PeopleService.get_person")

    async def create_person(self, admin: CurrentUser, data: PersonCreate) -> PersonDetail:
        raise not_implemented("PeopleService.create_person")

    async def update_person(
        self, admin: CurrentUser, person_id: uuid.UUID, data: PersonUpdate
    ) -> PersonDetail:
        raise not_implemented("PeopleService.update_person")

    async def delete_person(self, admin: CurrentUser, person_id: uuid.UUID) -> None:
        """Raise ApiError(409, "imported_person", ...) for a GitHub member."""
        raise not_implemented("PeopleService.delete_person")

    async def link_github(
        self, admin: CurrentUser, person_id: uuid.UUID, github_login: str
    ) -> PersonDetail:
        """Merge the manual card with the imported one and return the result.

        Assignments of both cards survive. Raise ApiError(404, "github_login_unknown",
        ..., field="github_login") when no imported member has that login.
        """
        raise not_implemented("PeopleService.link_github")
