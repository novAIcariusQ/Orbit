"""Organisation graph, including transactional hierarchy and visual edits."""

from __future__ import annotations

import math
import uuid

from sqlalchemy import func, or_, select, update

from app.api.errors import ApiError, not_found
from app.api.schemas import graph as schema
from app.models import Department, GraphEdge, GraphNode, Person, RelationType
from app.services.auth import CurrentUser
from app.services.base import Service
from app.services.product import audit, row


def node_view(node: GraphNode) -> schema.GraphNode:
    return schema.GraphNode(
        id=node.id,
        kind="person" if node.person_id else "department",
        x=node.x,
        y=node.y,
        department=node.department,
        person=node.person,
        department_ids=[department.id for department in node.person.departments]
        if node.person
        else [],
    )


def coordinates(x: float, y: float) -> None:
    if not math.isfinite(x) or not math.isfinite(y):
        raise ApiError(422, "validation_error", "Coordinates must be finite")


class GraphService(Service):
    async def _lock(self) -> None:
        await self.session.execute(select(func.pg_advisory_xact_lock(751326107)))

    async def graph(self) -> schema.Graph:
        nodes = await self.session.scalars(select(GraphNode).order_by(GraphNode.id))
        edges = await self.session.scalars(select(GraphEdge).order_by(GraphEdge.id))
        return schema.Graph(
            nodes=[node_view(node) for node in nodes],
            edges=list(edges),
            relation_types=await self.relation_types(),
        )

    async def _check_parent(self, parent_id, department_id=None) -> None:
        visited = {department_id}
        while parent_id:
            if parent_id in visited:
                raise ApiError(
                    409, "department_cycle", "Department hierarchy cycle", field="parent_id"
                )
            visited.add(parent_id)
            parent = await row(self.session, Department, parent_id)
            parent_id = parent.parent_id

    async def _department_data(self, department: Department) -> dict:
        parent = (
            await self.session.get(Department, department.parent_id)
            if department.parent_id
            else None
        )
        head = (
            await self.session.get(Person, department.head_person_id)
            if department.head_person_id
            else None
        )
        return {
            "name": department.name,
            "description": department.description,
            "parent": parent.name if parent else None,
            "head": head.name if head else None,
        }

    async def _node(self, node_id: uuid.UUID) -> GraphNode:
        node = await self.session.scalar(
            select(GraphNode)
            .where(GraphNode.id == node_id)
            .execution_options(populate_existing=True),
        )
        if node is None:
            raise not_found("Node")
        return node

    async def create_department(
        self, admin: CurrentUser, data: schema.DepartmentCreate
    ) -> schema.GraphNode:
        coordinates(data.x, data.y)
        await self._lock()
        await self._check_parent(data.parent_id)
        head = await row(self.session, Person, data.head_person_id) if data.head_person_id else None
        department = Department(head=head, **data.model_dump(exclude={"x", "y", "head_person_id"}))
        node = GraphNode(department=department, x=data.x, y=data.y)
        self.session.add(node)
        await self.session.flush()
        await audit(
            self.session,
            admin,
            "department",
            department,
            department.name,
            "create",
            after=await self._department_data(department),
        )
        result = node_view(node)
        await self.session.commit()
        return result

    async def update_department(
        self,
        admin: CurrentUser,
        department_id: uuid.UUID,
        data: schema.DepartmentUpdate,
    ) -> schema.GraphNode:
        await self._lock()
        department = await row(self.session, Department, department_id)
        before = await self._department_data(department)
        for key, value in data.model_dump(exclude_unset=True).items():
            if key == "parent_id":
                await self._check_parent(value, department_id)
            if key == "head_person_id":
                department.head = await row(self.session, Person, value) if value else None
            if key != "name" or value is not None:
                setattr(department, key, value)
        await audit(
            self.session,
            admin,
            "department",
            department,
            department.name,
            "update",
            before=before,
            after=await self._department_data(department),
        )
        node = await self.session.scalar(
            select(GraphNode).where(GraphNode.department_id == department_id)
        )
        result = node_view(node)
        await self.session.commit()
        return result

    async def add_person(
        self, admin: CurrentUser, data: schema.PersonNodeCreate
    ) -> schema.GraphNode:
        await self._lock()
        coordinates(data.x, data.y)
        person = await row(self.session, Person, data.person_id)
        if await self.session.scalar(select(GraphNode.id).where(GraphNode.person_id == person.id)):
            raise ApiError(409, "already_exists", "This person already has a graph node")
        node = GraphNode(person=person, x=data.x, y=data.y)
        self.session.add(node)
        await audit(self.session, admin, "graph_node", node, person.name, "create")
        result = node_view(node)
        await self.session.commit()
        return result

    async def move_nodes(self, admin: CurrentUser, positions: list[schema.NodePosition]) -> None:
        await self._lock()
        for position in positions:
            coordinates(position.x, position.y)
        nodes = {
            node.id: node
            for node in await self.session.scalars(
                select(GraphNode).where(GraphNode.id.in_([position.id for position in positions])),
            )
        }
        if len(nodes) != len({position.id for position in positions}):
            raise not_found("Node")
        for position in positions:
            node = nodes[position.id]
            before = {"x": node.x, "y": node.y}
            node.x, node.y = position.x, position.y
            await audit(
                self.session,
                admin,
                "graph_node",
                node,
                (node.person or node.department).name,
                "move",
                before=before,
                after={"x": node.x, "y": node.y},
            )
        await self.session.commit()

    async def delete_node(self, admin: CurrentUser, node_id: uuid.UUID) -> None:
        await self._lock()
        node = await self._node(node_id)
        edges = list(
            await self.session.scalars(
                select(GraphEdge).where(
                    or_(GraphEdge.from_node_id == node.id, GraphEdge.to_node_id == node.id)
                ),
            )
        )
        for edge in edges:
            snapshot = await self._edge_data(edge)
            await audit(
                self.session, admin, "graph_edge", edge, snapshot["type"], "delete", before=snapshot
            )
        if node.department:
            department = node.department
            await self.session.execute(
                update(Department)
                .where(Department.parent_id == department.id)
                .values(parent_id=department.parent_id),
            )
            await audit(
                self.session,
                admin,
                "department",
                department,
                department.name,
                "delete",
                before=await self._department_data(department),
            )
            await self.session.delete(department)
        else:
            await audit(self.session, admin, "graph_node", node, node.person.name, "delete")
            await self.session.delete(node)
        await self.session.commit()

    async def _edge_data(self, edge: GraphEdge) -> dict:
        start = await self._node(edge.from_node_id)
        finish = await self._node(edge.to_node_id)
        return {
            "from": (start.person or start.department).name,
            "to": (finish.person or finish.department).name,
            "type": edge.relation_type.name_en,
            "description": edge.description,
        }

    async def create_edge(self, admin: CurrentUser, data: schema.EdgeCreate) -> schema.GraphEdge:
        await self._lock()
        await self._node(data.from_node_id)
        await self._node(data.to_node_id)
        relation_type = await row(self.session, RelationType, data.type_id)
        edge = GraphEdge(relation_type=relation_type, **data.model_dump(exclude={"type_id"}))
        self.session.add(edge)
        await self.session.flush()
        await audit(
            self.session,
            admin,
            "graph_edge",
            edge,
            relation_type.name_en,
            "create",
            after=await self._edge_data(edge),
        )
        result = schema.GraphEdge.model_validate(edge)
        await self.session.commit()
        return result

    async def update_edge(
        self, admin: CurrentUser, edge_id: uuid.UUID, data: schema.EdgeUpdate
    ) -> schema.GraphEdge:
        await self._lock()
        edge = await row(self.session, GraphEdge, edge_id)
        before = await self._edge_data(edge)
        if data.type_id is not None:
            edge.relation_type = await row(self.session, RelationType, data.type_id)
        if "description" in data.model_fields_set:
            edge.description = data.description
        await audit(
            self.session,
            admin,
            "graph_edge",
            edge,
            edge.relation_type.name_en,
            "update",
            before=before,
            after=await self._edge_data(edge),
        )
        result = schema.GraphEdge.model_validate(edge)
        await self.session.commit()
        return result

    async def delete_edge(self, admin: CurrentUser, edge_id: uuid.UUID) -> None:
        await self._lock()
        edge = await row(self.session, GraphEdge, edge_id)
        await audit(
            self.session,
            admin,
            "graph_edge",
            edge,
            edge.relation_type.name_en,
            "delete",
            before=await self._edge_data(edge),
        )
        await self.session.delete(edge)
        await self.session.commit()

    async def relation_types(self) -> list[schema.RelationType]:
        records = await self.session.scalars(
            select(RelationType).order_by(RelationType.is_builtin.desc(), RelationType.name_en),
        )
        return [schema.RelationType.model_validate(record) for record in records]

    async def create_relation_type(
        self,
        admin: CurrentUser,
        data: schema.RelationTypeCreate,
    ) -> schema.RelationType:
        relation = RelationType(**data.model_dump())
        self.session.add(relation)
        await self.session.flush()
        result = schema.RelationType.model_validate(relation)
        await audit(
            self.session,
            admin,
            "relation_type",
            relation,
            relation.name_en,
            "create",
            after=result.model_dump(),
        )
        await self.session.commit()
        return result

    async def update_relation_type(
        self,
        admin: CurrentUser,
        type_id: uuid.UUID,
        data: schema.RelationTypeUpdate,
    ) -> schema.RelationType:
        await self._lock()
        relation = await row(self.session, RelationType, type_id)
        before = schema.RelationType.model_validate(relation).model_dump()
        for key, value in data.model_dump(exclude_none=True).items():
            setattr(relation, key, value)
        result = schema.RelationType.model_validate(relation)
        await audit(
            self.session,
            admin,
            "relation_type",
            relation,
            relation.name_en,
            "update",
            before=before,
            after=result.model_dump(),
        )
        await self.session.commit()
        return result

    async def delete_relation_type(self, admin: CurrentUser, type_id: uuid.UUID) -> None:
        await self._lock()
        relation = await row(self.session, RelationType, type_id)
        referenced = await self.session.scalar(
            select(GraphEdge.id).where(GraphEdge.type_id == type_id).limit(1)
        )
        if relation.is_builtin or referenced:
            raise ApiError(409, "in_use", "This relation type cannot be deleted")
        await audit(
            self.session,
            admin,
            "relation_type",
            relation,
            relation.name_en,
            "delete",
            before=schema.RelationType.model_validate(relation).model_dump(),
        )
        await self.session.delete(relation)
        await self.session.commit()
