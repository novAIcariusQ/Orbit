"""The organisation graph in memory."""

from __future__ import annotations

import uuid
from typing import Any

from app.api.errors import ApiError
from app.api.schemas.common import PersonRef
from app.api.schemas.graph import (
    Department,
    DepartmentCreate,
    DepartmentUpdate,
    EdgeCreate,
    EdgeUpdate,
    Graph,
    GraphEdge,
    GraphNode,
    NodePosition,
    PersonNodeCreate,
    RelationType,
    RelationTypeCreate,
    RelationTypeUpdate,
)
from app.api.schemas.people import DepartmentRef
from app.services.auth import CurrentUser
from app.services.graph import GraphService
from devserver.store import Store, find


class DevGraph(GraphService):
    def __init__(self, store: Store) -> None:
        self.store = store

    async def graph(self) -> Graph:
        return Graph(
            nodes=[self._with_departments(node) for node in self.store.nodes.values()],
            edges=list(self.store.edges.values()),
            relation_types=list(self.store.relation_types.values()),
        )

    def _with_departments(self, node: GraphNode) -> GraphNode:
        if node.person is None:
            return node
        departments = self.store.people[node.person.id].departments
        return node.model_copy(update={"department_ids": [row.id for row in departments]})

    def _department_nodes(self) -> dict[uuid.UUID, GraphNode]:
        return {node.department.id: node for node in self.store.nodes.values() if node.department}

    def _head(self, person_id: uuid.UUID | None) -> PersonRef | None:
        return self.store.person_ref(person_id) if person_id else None

    def _department_values(self, department: Department) -> dict[str, Any]:
        parent = self._department_nodes().get(department.parent_id)
        return {
            "name": department.name,
            "description": department.description,
            "parent": parent.department.name if parent else None,
            "head": department.head.name if department.head else None,
        }

    def _edge_values(self, edge: GraphEdge) -> dict[str, Any]:
        return {
            "from": self.store.node_name(edge.from_node_id),
            "to": self.store.node_name(edge.to_node_id),
            "type": self.store.relation_types[edge.type_id].name_en,
            "description": edge.description,
        }

    def _edge_label(self, edge: GraphEdge) -> str:
        return " - ".join(map(self.store.node_name, (edge.from_node_id, edge.to_node_id)))

    async def create_department(self, admin: CurrentUser, data: DepartmentCreate) -> GraphNode:
        if data.parent_id:
            find(self._department_nodes(), data.parent_id, "Department")
        department = Department(
            id=uuid.uuid4(),
            name=data.name,
            description=data.description,
            parent_id=data.parent_id,
            head=self._head(data.head_person_id),
        )
        node = GraphNode(
            id=uuid.uuid4(), kind="department", x=data.x, y=data.y, department=department
        )
        self.store.nodes[node.id] = node
        self.store.record(
            admin,
            "department",
            department.id,
            department.name,
            "create",
            after=self._department_values(department),
        )
        return node

    async def update_department(
        self, admin: CurrentUser, department_id: uuid.UUID, data: DepartmentUpdate
    ) -> GraphNode:
        nodes = self._department_nodes()
        node = find(nodes, department_id, "Department")
        department = node.department
        before = self._department_values(department)
        sent = data.model_fields_set
        if "parent_id" in sent:
            self._require_no_cycle(nodes, department_id, data.parent_id)
            department.parent_id = data.parent_id
        if "head_person_id" in sent:
            department.head = self._head(data.head_person_id)
        if "description" in sent:
            department.description = data.description
        if data.name:
            department.name = data.name
            for person in self.store.people.values():
                person.departments = [
                    DepartmentRef(id=row.id, name=data.name) if row.id == department_id else row
                    for row in person.departments
                ]
        after = self._department_values(department)
        self.store.record_changes(
            admin, "department", department_id, department.name, before, after
        )
        return node

    @staticmethod
    def _require_no_cycle(
        nodes: dict[uuid.UUID, GraphNode], department_id: uuid.UUID, parent_id: uuid.UUID | None
    ) -> None:
        while parent_id is not None:
            if parent_id == department_id:
                raise ApiError(
                    409, "department_cycle", "A department cannot contain itself", field="parent_id"
                )
            parent_id = find(nodes, parent_id, "Department").department.parent_id

    async def add_person(self, admin: CurrentUser, data: PersonNodeCreate) -> GraphNode:
        person = self.store.person_ref(data.person_id)
        if any(node.person and node.person.id == person.id for node in self.store.nodes.values()):
            raise ApiError(409, "already_exists", "The person is already on the graph")
        node = GraphNode(id=uuid.uuid4(), kind="person", x=data.x, y=data.y, person=person)
        self.store.nodes[node.id] = node
        self.store.record(
            admin, "graph_node", node.id, person.name, "create", after={"name": person.name}
        )
        return self._with_departments(node)

    async def move_nodes(self, admin: CurrentUser, positions: list[NodePosition]) -> None:
        nodes = [find(self.store.nodes, position.id, "Node") for position in positions]
        for node, position in zip(nodes, positions, strict=True):
            before = {"x": node.x, "y": node.y}
            node.x, node.y = position.x, position.y
            after = {"x": node.x, "y": node.y}
            name = self.store.node_name(node.id)
            self.store.record(admin, "graph_node", node.id, name, "update", before, after)

    async def delete_node(self, admin: CurrentUser, node_id: uuid.UUID) -> None:
        store = self.store
        node = find(store.nodes, node_id, "Node")
        name = store.node_name(node_id)
        del store.nodes[node_id]
        store.edges = {
            key: edge
            for key, edge in store.edges.items()
            if node_id not in (edge.from_node_id, edge.to_node_id)
        }
        if node.department:
            self._dissolve(node.department)
        store.record(admin, "graph_node", node_id, name, "delete", before={"name": name})

    def _dissolve(self, gone: Department) -> None:
        for node in self.store.nodes.values():
            if node.department and node.department.parent_id == gone.id:
                node.department.parent_id = gone.parent_id
        for person in self.store.people.values():
            person.departments = [row for row in person.departments if row.id != gone.id]

    async def create_edge(self, admin: CurrentUser, data: EdgeCreate) -> GraphEdge:
        if data.from_node_id == data.to_node_id:
            raise ApiError(422, "invalid", "An edge needs two nodes", field="to_node_id")
        find(self.store.nodes, data.from_node_id, "Node")
        find(self.store.nodes, data.to_node_id, "Node")
        find(self.store.relation_types, data.type_id, "Relation type")
        edge = GraphEdge(id=uuid.uuid4(), **data.model_dump())
        self.store.edges[edge.id] = edge
        self.store.record(
            admin,
            "graph_edge",
            edge.id,
            self._edge_label(edge),
            "create",
            after=self._edge_values(edge),
        )
        return edge

    async def update_edge(
        self, admin: CurrentUser, edge_id: uuid.UUID, data: EdgeUpdate
    ) -> GraphEdge:
        edge = find(self.store.edges, edge_id, "Edge")
        before = self._edge_values(edge)
        if data.type_id:
            find(self.store.relation_types, data.type_id, "Relation type")
            edge.type_id = data.type_id
        if "description" in data.model_fields_set:
            edge.description = data.description
        self.store.record_changes(
            admin, "graph_edge", edge_id, self._edge_label(edge), before, self._edge_values(edge)
        )
        return edge

    async def delete_edge(self, admin: CurrentUser, edge_id: uuid.UUID) -> None:
        edge = find(self.store.edges, edge_id, "Edge")
        del self.store.edges[edge_id]
        self.store.record(
            admin,
            "graph_edge",
            edge_id,
            self._edge_label(edge),
            "delete",
            before=self._edge_values(edge),
        )

    async def relation_types(self) -> list[RelationType]:
        return list(self.store.relation_types.values())

    async def create_relation_type(
        self, admin: CurrentUser, data: RelationTypeCreate
    ) -> RelationType:
        row = RelationType(id=uuid.uuid4(), is_builtin=False, **data.model_dump())
        self.store.relation_types[row.id] = row
        self.store.record(
            admin, "relation_type", row.id, row.name_en, "create", after=data.model_dump()
        )
        return row

    async def update_relation_type(
        self, admin: CurrentUser, type_id: uuid.UUID, data: RelationTypeUpdate
    ) -> RelationType:
        row = find(self.store.relation_types, type_id, "Relation type")
        changes = data.model_dump(exclude_none=True)
        before = {name: getattr(row, name) for name in changes}
        for name, value in changes.items():
            setattr(row, name, value)
        self.store.record(admin, "relation_type", type_id, row.name_en, "update", before, changes)
        return row

    async def delete_relation_type(self, admin: CurrentUser, type_id: uuid.UUID) -> None:
        row = find(self.store.relation_types, type_id, "Relation type")
        if row.is_builtin or any(edge.type_id == type_id for edge in self.store.edges.values()):
            raise ApiError(409, "in_use", "The relation type is built in or still used")
        del self.store.relation_types[type_id]
        self.store.record(
            admin, "relation_type", type_id, row.name_en, "delete", before={"name": row.name_en}
        )
