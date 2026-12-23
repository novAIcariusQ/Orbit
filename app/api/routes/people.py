"""The people directory."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Admin, Member
from app.api.schemas.common import Page, PersonRef
from app.api.schemas.people import (
    DepartmentRef,
    GithubLink,
    PeopleQuery,
    Person,
    PersonCreate,
    PersonDetail,
    PersonUpdate,
)
from app.services.people import PeopleService

router = APIRouter(prefix="/people", tags=["people"])
Service = Annotated[PeopleService, Depends()]


@router.get("", response_model=Page[Person])
async def list_people(
    query: Annotated[PeopleQuery, Query()], _: Member, people: Service
) -> Page[Person]:
    return await people.list_people(query)


@router.post("", response_model=PersonDetail, status_code=201)
async def create_person(data: PersonCreate, admin: Admin, people: Service) -> PersonDetail:
    return await people.create_person(admin, data)


@router.get("/assignable", response_model=list[PersonRef])
async def list_assignable(
    _: Member, people: Service, q: Annotated[str | None, Query(max_length=200)] = None
) -> list[PersonRef]:
    return await people.assignable(q)


@router.get("/departments", response_model=list[DepartmentRef])
async def list_departments(_: Member, people: Service) -> list[DepartmentRef]:
    return await people.departments()


@router.get("/{person_id}", response_model=PersonDetail)
async def read_person(person_id: uuid.UUID, _: Member, people: Service) -> PersonDetail:
    return await people.get_person(person_id)


@router.patch("/{person_id}", response_model=PersonDetail)
async def update_person(
    person_id: uuid.UUID, data: PersonUpdate, admin: Admin, people: Service
) -> PersonDetail:
    return await people.update_person(admin, person_id, data)


@router.delete("/{person_id}", status_code=204, response_model=None)
async def delete_person(person_id: uuid.UUID, admin: Admin, people: Service) -> None:
    await people.delete_person(admin, person_id)


@router.post("/{person_id}/github", response_model=PersonDetail)
async def link_github(
    person_id: uuid.UUID, data: GithubLink, admin: Admin, people: Service
) -> PersonDetail:
    return await people.link_github(admin, person_id, data.github_login)
