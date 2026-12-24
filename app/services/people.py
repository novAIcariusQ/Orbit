"""People directory and its links to GitHub members, tasks and the graph."""

from __future__ import annotations

import re
import unicodedata
import uuid

from sqlalchemy import Text, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.api.errors import ApiError, not_found
from app.api.schemas import people as schema
from app.api.schemas.backlog import TaskQuery
from app.api.schemas.common import Page, PersonRef
from app.models import Department, GraphEdge, GraphNode, TaskAssignment, User
from app.models import Person as PersonRow
from app.services.auth import CurrentUser
from app.services.backlog import BacklogService
from app.services.base import Service
from app.services.product import audit, page_rows, result_page, row


class PeopleService(Service):
    async def list_people(self, query: schema.PeopleQuery) -> Page[schema.Person]:
        statement = self._query(query.q)
        if query.source == "github":
            statement = statement.where(PersonRow.github_id.is_not(None))
        if query.source == "manual":
            statement = statement.where(PersonRow.github_id.is_(None))
        if query.department:
            statement = statement.where(
                PersonRow.departments.any(Department.id == query.department)
            )
        people, total = await page_rows(self.session, statement, query)
        access = await self._access([person.id for person in people])
        return result_page([self._view(person, access) for person in people], total, query)

    async def assignable(self, q: str | None) -> list[PersonRef]:
        people = await self.session.scalars(self._query(q).limit(20))
        return [PersonRef.model_validate(person) for person in people]

    @staticmethod
    def _query(q: str | None):
        statement = select(PersonRow).order_by(func.lower(PersonRow.name), PersonRow.id)
        if q:
            value = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            statement = statement.where(
                or_(
                    PersonRow.name.ilike(value),
                    PersonRow.github_login.ilike(value),
                    PersonRow.title.ilike(value),
                    PersonRow.skills.cast(Text).ilike(value),
                )
            )
        return statement

    async def _access(self, person_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        return set(
            await self.session.scalars(
                select(User.person_id).where(
                    User.is_active.is_(True), User.person_id.in_(person_ids)
                ),
            )
        )

    @staticmethod
    def _view(person: PersonRow, access: set[uuid.UUID]) -> schema.Person:
        return schema.Person(
            **PersonRef.model_validate(person).model_dump(),
            email=person.email,
            telegram=person.telegram,
            title=person.title,
            skills=person.skills,
            departments=person.departments,
            has_access=person.id in access,
        )

    async def departments(self) -> list[schema.DepartmentRef]:
        records = await self.session.scalars(select(Department).order_by(Department.name))
        return [schema.DepartmentRef.model_validate(record) for record in records]

    async def get_person(self, person_id: uuid.UUID) -> schema.PersonDetail:
        person = await row(self.session, PersonRow, person_id)
        view = self._view(person, await self._access([person.id]))
        tasks = await BacklogService(self.session).list_tasks(
            TaskQuery(assignee=[person.id], page_size=50),
        )
        return schema.PersonDetail(
            **view.model_dump(),
            tasks=tasks.items,
            relations=await self._relations(person.id),
        )

    async def _relations(self, person_id: uuid.UUID) -> list[schema.PersonRelation]:
        node = await self.session.scalar(select(GraphNode).where(GraphNode.person_id == person_id))
        if node is None:
            return []
        edges = list(
            await self.session.scalars(
                select(GraphEdge)
                .where(or_(GraphEdge.from_node_id == node.id, GraphEdge.to_node_id == node.id))
                .order_by(GraphEdge.id),
            )
        )
        others = {
            edge.to_node_id if edge.from_node_id == node.id else edge.from_node_id for edge in edges
        }
        nodes = {
            other.id: other
            for other in await self.session.scalars(
                select(GraphNode).where(GraphNode.id.in_(others)),
            )
        }
        return [
            schema.PersonRelation(
                type_name_en=edge.relation_type.name_en,
                type_name_pt=edge.relation_type.name_pt,
                directed=edge.relation_type.directed,
                outgoing=edge.from_node_id == node.id,
                other_name=(other.person or other.department).name,
                other_person_id=other.person_id,
                description=edge.description,
            )
            for edge in edges
            for other in [
                nodes[edge.to_node_id if edge.from_node_id == node.id else edge.from_node_id]
            ]
        ]

    async def _departments(self, ids: list[uuid.UUID]) -> list[Department]:
        records = list(await self.session.scalars(select(Department).where(Department.id.in_(ids))))
        if len(records) != len(set(ids)):
            raise not_found("Department")
        return records

    async def create_person(
        self, admin: CurrentUser, data: schema.PersonCreate
    ) -> schema.PersonDetail:
        identifier = uuid.uuid4()
        normalized = unicodedata.normalize("NFKD", data.name).encode("ascii", "ignore").decode()
        slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-") or "person"
        slug = slug[:23].rstrip("-")
        base_slug = slug
        await self.session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(base_slug, 1)))
        )
        if await self.session.scalar(select(PersonRow.id).where(PersonRow.assignment_slug == slug)):
            slug = f"{base_slug}-{identifier.hex[:12]}"
        person = PersonRow(
            id=identifier,
            assignment_slug=slug,
            departments=await self._departments(data.department_ids),
            **data.model_dump(exclude={"department_ids"}),
        )
        self.session.add(person)
        await audit(
            self.session,
            admin,
            "person",
            person,
            person.name,
            "create",
            after=(self._view(person, set()).model_dump()),
        )
        output = await self.get_person(person.id)
        await self.session.commit()
        return output

    async def update_person(
        self,
        admin: CurrentUser,
        person_id: uuid.UUID,
        data: schema.PersonUpdate,
    ) -> schema.PersonDetail:
        person = await row(self.session, PersonRow, person_id)
        access = await self._access([person_id])
        before = self._view(person, access).model_dump()
        for key, value in data.model_dump(exclude_unset=True).items():
            if key == "department_ids":
                person.departments = await self._departments(value or [])
            elif key != "name" or value is not None:
                setattr(person, key, [] if key == "skills" and value is None else value)
        await audit(
            self.session,
            admin,
            "person",
            person,
            person.name,
            "update",
            before=before,
            after=self._view(person, access).model_dump(),
        )
        output = await self.get_person(person.id)
        await self.session.commit()
        return output

    async def delete_person(self, admin: CurrentUser, person_id: uuid.UUID) -> None:
        person = await row(self.session, PersonRow, person_id)
        if person.github_id:
            raise ApiError(409, "imported_person", "A GitHub member cannot be deleted manually")
        await audit(
            self.session,
            admin,
            "person",
            person,
            person.name,
            "delete",
            before=self._view(person, await self._access([person_id])).model_dump(),
        )
        await self.session.delete(person)
        await self.session.commit()

    async def link_github(
        self,
        admin: CurrentUser,
        person_id: uuid.UUID,
        github_login: str,
    ) -> schema.PersonDetail:
        records = list(
            await self.session.scalars(
                select(PersonRow)
                .where(
                    or_(
                        PersonRow.id == person_id,
                        func.lower(PersonRow.github_login) == github_login.lower(),
                    )
                )
                .order_by(PersonRow.id)
                .with_for_update(of=PersonRow),
            )
        )
        manual = next((person for person in records if person.id == person_id), None)
        imported = next(
            (
                person
                for person in records
                if person.github_login and person.github_login.lower() == github_login.lower()
            ),
            None,
        )
        if manual is None:
            raise not_found("Person")
        if imported is None:
            raise ApiError(
                404, "github_login_unknown", "GitHub member not found", field="github_login"
            )
        if manual.id == imported.id:
            return await self.get_person(imported.id)
        if manual.github_id is not None:
            raise ApiError(409, "already_exists", "This card already belongs to a GitHub member")
        for field in ("email", "telegram", "title"):
            setattr(imported, field, getattr(manual, field) or getattr(imported, field))
        imported.name = manual.name
        imported.skills = list(dict.fromkeys(imported.skills + manual.skills))
        imported.departments = list(
            {
                department.id: department
                for department in imported.departments + manual.departments
            }.values()
        )
        # Keep the existing manual label usable until the next explicit assignment edit.
        slug = manual.assignment_slug
        manual.assignment_slug = None
        await self.session.flush()
        imported.assignment_slug = imported.assignment_slug or slug
        assignments = await self.session.scalars(
            select(TaskAssignment).where(TaskAssignment.person_id == manual.id),
        )
        for assignment in assignments:
            await self.session.execute(
                insert(TaskAssignment)
                .values(
                    task_id=assignment.task_id,
                    person_id=imported.id,
                    source=assignment.source,
                )
                .on_conflict_do_nothing(),
            )
        await self.session.execute(
            update(User).where(User.person_id == manual.id).values(person_id=imported.id),
        )
        await self.session.execute(
            update(Department)
            .where(Department.head_person_id == manual.id)
            .values(head_person_id=imported.id),
        )
        nodes = {
            node.person_id: node
            for node in await self.session.scalars(
                select(GraphNode).where(GraphNode.person_id.in_([manual.id, imported.id])),
            )
        }
        if manual.id in nodes:
            old_node = nodes[manual.id]
            if imported.id in nodes:
                new_id = nodes[imported.id].id
                for endpoint in (GraphEdge.from_node_id, GraphEdge.to_node_id):
                    await self.session.execute(
                        update(GraphEdge)
                        .where(endpoint == old_node.id)
                        .values({endpoint.key: new_id}),
                    )
                await self.session.execute(delete(GraphNode).where(GraphNode.id == old_node.id))
            else:
                old_node.person_id = imported.id
        await audit(
            self.session,
            admin,
            "person",
            imported,
            imported.name,
            "merge",
            before={"person": manual.name},
            after={"person": imported.name, "github_login": github_login},
        )
        await self.session.delete(manual)
        await self.session.flush()
        output = await self.get_person(imported.id)
        await self.session.commit()
        return output
