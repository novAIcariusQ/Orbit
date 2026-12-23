"""The people directory in memory."""

from __future__ import annotations

import uuid
from typing import Any

from app.api.errors import ApiError
from app.api.schemas.common import Page, PersonRef
from app.api.schemas.people import (
    DepartmentRef,
    PeopleQuery,
    Person,
    PersonCreate,
    PersonDetail,
    PersonRelation,
    PersonUpdate,
)
from app.services.auth import CurrentUser
from app.services.people import PeopleService
from devserver.store import Store, find, paginate

ASSIGNABLE_LIMIT = 20
TASK_LIMIT = 50


class DevPeople(PeopleService):
    def __init__(self, store: Store) -> None:
        self.store = store

    async def list_people(self, query: PeopleQuery) -> Page[Person]:
        rows = [person for person in self.store.people.values() if self._matches(person, query)]
        rows.sort(key=lambda person: person.name.lower())
        return paginate(rows, query)

    @staticmethod
    def _matches(person: Person, query: PeopleQuery) -> bool:
        text = " ".join(
            [person.name, person.github_login or "", person.title or "", *person.skills]
        ).lower()
        departments = {department.id for department in person.departments}
        return (
            all(word in text for word in (query.q or "").lower().split())
            and (query.source is None or (query.source == "github") == bool(person.github_login))
            and (query.department is None or query.department in departments)
        )

    async def assignable(self, q: str | None) -> list[PersonRef]:
        words = (q or "").lower().split()
        rows = [
            person
            for person in self.store.people.values()
            if all(word in f"{person.name} {person.github_login}".lower() for word in words)
        ]
        rows.sort(key=lambda person: person.name.lower())
        return [PersonRef.model_validate(person) for person in rows[:ASSIGNABLE_LIMIT]]

    async def departments(self) -> list[DepartmentRef]:
        return self.store.departments()

    async def get_person(self, person_id: uuid.UUID) -> PersonDetail:
        person = find(self.store.people, person_id, "Person")
        tasks = [
            task
            for task in self.store.tasks.values()
            if task.state == "open" and any(row.id == person_id for row in task.assignees)
        ]
        tasks.sort(key=lambda task: task.updated_at, reverse=True)
        return PersonDetail(
            **person.model_dump(),
            tasks=tasks[:TASK_LIMIT],
            relations=self._relations(person_id),
        )

    def _relations(self, person_id: uuid.UUID) -> list[PersonRelation]:
        store = self.store
        node_ids = {
            node.id for node in store.nodes.values() if node.person and node.person.id == person_id
        }
        relations = []
        for edge in store.edges.values():
            if node_ids.isdisjoint((edge.from_node_id, edge.to_node_id)):
                continue
            outgoing = edge.from_node_id in node_ids
            other = store.nodes[edge.to_node_id if outgoing else edge.from_node_id]
            kind = store.relation_types[edge.type_id]
            relations.append(
                PersonRelation(
                    type_name_en=kind.name_en,
                    type_name_pt=kind.name_pt,
                    directed=kind.directed,
                    outgoing=outgoing,
                    other_name=(other.person or other.department).name,
                    other_person_id=other.person.id if other.person else None,
                    description=edge.description,
                )
            )
        return relations

    def _departments(self, department_ids: list[uuid.UUID]) -> list[DepartmentRef]:
        known = {department.id: department for department in self.store.departments()}
        return [find(known, department_id, "Department") for department_id in department_ids]

    async def create_person(self, admin: CurrentUser, data: PersonCreate) -> PersonDetail:
        person = Person(
            id=uuid.uuid4(),
            **data.model_dump(exclude={"department_ids"}),
            departments=self._departments(data.department_ids),
            has_access=False,
        )
        self.store.people[person.id] = person
        self.store.record(
            admin, "person", person.id, person.name, "create", after={"name": person.name}
        )
        return await self.get_person(person.id)

    async def update_person(
        self, admin: CurrentUser, person_id: uuid.UUID, data: PersonUpdate
    ) -> PersonDetail:
        person = find(self.store.people, person_id, "Person")
        before = self._audit_values(person)
        if data.department_ids is not None:
            person.departments = self._departments(data.department_ids)
        for name, value in data.model_dump(exclude_unset=True, exclude={"department_ids"}).items():
            setattr(person, name, value)
        self._refresh_refs(person)
        self.store.record_changes(
            admin, "person", person_id, person.name, before, self._audit_values(person)
        )
        return await self.get_person(person_id)

    @staticmethod
    def _audit_values(person: Person) -> dict[str, Any]:
        values = person.model_dump(include={"name", "email", "telegram", "title", "skills"})
        return values | {"departments": [department.name for department in person.departments]}

    def _refresh_refs(self, person: Person) -> None:
        """Tasks and graph nodes keep a copy of the short form."""
        ref = PersonRef.model_validate(person)
        for task in self.store.tasks.values():
            task.assignees = [ref if row.id == person.id else row for row in task.assignees]
        for node in self.store.nodes.values():
            if node.person and node.person.id == person.id:
                node.person = ref
            if node.department and node.department.head and node.department.head.id == person.id:
                node.department.head = ref

    async def delete_person(self, admin: CurrentUser, person_id: uuid.UUID) -> None:
        person = find(self.store.people, person_id, "Person")
        if person.github_login:
            raise ApiError(409, "imported_person", "GitHub members come back with the next sync")
        self._detach(person_id)
        self.store.record(
            admin, "person", person_id, person.name, "delete", before={"name": person.name}
        )

    def _detach(self, person_id: uuid.UUID) -> None:
        store = self.store
        for task in store.tasks.values():
            task.assignees = [row for row in task.assignees if row.id != person_id]
        gone = {
            node.id for node in store.nodes.values() if node.person and node.person.id == person_id
        }
        store.nodes = {key: node for key, node in store.nodes.items() if key not in gone}
        store.edges = {
            key: edge
            for key, edge in store.edges.items()
            if gone.isdisjoint((edge.from_node_id, edge.to_node_id))
        }
        for node in store.nodes.values():
            if node.department and node.department.head and node.department.head.id == person_id:
                node.department.head = None
        del store.people[person_id]

    async def link_github(
        self, admin: CurrentUser, person_id: uuid.UUID, github_login: str
    ) -> PersonDetail:
        manual = find(self.store.people, person_id, "Person")
        imported = next(
            (
                person
                for person in self.store.people.values()
                if person.github_login and person.github_login.lower() == github_login.lower()
            ),
            None,
        )
        if imported is None:
            raise ApiError(
                404, "github_login_unknown", "No member has this login", field="github_login"
            )
        if manual.github_login:
            raise ApiError(409, "already_exists", "The card is already linked to GitHub")
        for name in ("email", "telegram", "title"):
            setattr(imported, name, getattr(manual, name) or getattr(imported, name))
        imported.skills = list(dict.fromkeys(manual.skills + imported.skills))
        known = {row.id: row for row in (*imported.departments, *manual.departments)}
        imported.departments = list(known.values())
        self._reassign(manual.id, PersonRef.model_validate(imported))
        self._detach(manual.id)
        self.store.record(
            admin,
            "person",
            imported.id,
            imported.name,
            "update",
            after={"github_login": github_login},
        )
        return await self.get_person(imported.id)

    def _reassign(self, old_id: uuid.UUID, new: PersonRef) -> None:
        for task in self.store.tasks.values():
            if any(row.id == old_id for row in task.assignees):
                kept = [row for row in task.assignees if row.id not in (old_id, new.id)]
                task.assignees = [*kept, new]
        for credentials in self.store.credentials.values():
            if credentials.person_id == old_id:
                credentials.person_id = new.id
