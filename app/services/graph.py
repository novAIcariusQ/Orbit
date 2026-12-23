"""The organisation graph (stage 2). Owner: Backend."""

from __future__ import annotations

import uuid

from app.api.errors import not_implemented
from app.api.schemas.graph import (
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
from app.services.auth import CurrentUser
from app.services.base import Service


class GraphService(Service):
    async def graph(self) -> Graph:
        raise not_implemented("GraphService.graph")

    async def create_department(self, admin: CurrentUser, data: DepartmentCreate) -> GraphNode:
        """Create the department together with its node."""
        raise not_implemented("GraphService.create_department")

    async def update_department(
        self, admin: CurrentUser, department_id: uuid.UUID, data: DepartmentUpdate
    ) -> GraphNode:
        """Raise ApiError(409, "department_cycle", ..., field="parent_id") for a loop."""
        raise not_implemented("GraphService.update_department")

    async def add_person(self, admin: CurrentUser, data: PersonNodeCreate) -> GraphNode:
        """Raise ApiError(409, "already_exists", ...) when the person is on the graph."""
        raise not_implemented("GraphService.add_person")

    async def move_nodes(self, admin: CurrentUser, positions: list[NodePosition]) -> None:
        """All positions or none, in one transaction."""
        raise not_implemented("GraphService.move_nodes")

    async def delete_node(self, admin: CurrentUser, node_id: uuid.UUID) -> None:
        """Remove the node and its edges.

        A department goes away and its children move up to its parent. A person
        only leaves the graph: the People card stays.
        """
        raise not_implemented("GraphService.delete_node")

    async def create_edge(self, admin: CurrentUser, data: EdgeCreate) -> GraphEdge:
        raise not_implemented("GraphService.create_edge")

    async def update_edge(
        self, admin: CurrentUser, edge_id: uuid.UUID, data: EdgeUpdate
    ) -> GraphEdge:
        raise not_implemented("GraphService.update_edge")

    async def delete_edge(self, admin: CurrentUser, edge_id: uuid.UUID) -> None:
        raise not_implemented("GraphService.delete_edge")

    async def relation_types(self) -> list[RelationType]:
        raise not_implemented("GraphService.relation_types")

    async def create_relation_type(
        self, admin: CurrentUser, data: RelationTypeCreate
    ) -> RelationType:
        raise not_implemented("GraphService.create_relation_type")

    async def update_relation_type(
        self, admin: CurrentUser, type_id: uuid.UUID, data: RelationTypeUpdate
    ) -> RelationType:
        raise not_implemented("GraphService.update_relation_type")

    async def delete_relation_type(self, admin: CurrentUser, type_id: uuid.UUID) -> None:
        """Raise ApiError(409, "in_use", ...) while edges use it or it is built in."""
        raise not_implemented("GraphService.delete_relation_type")
