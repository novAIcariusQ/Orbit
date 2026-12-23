"""The organisation graph (stage 2)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Admin, Member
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
from app.services.graph import GraphService

router = APIRouter(prefix="/graph", tags=["org graph"])
Service = Annotated[GraphService, Depends()]


@router.get("", response_model=Graph)
async def read_graph(_: Member, graph: Service) -> Graph:
    return await graph.graph()


@router.post("/departments", response_model=GraphNode, status_code=201)
async def create_department(data: DepartmentCreate, admin: Admin, graph: Service) -> GraphNode:
    return await graph.create_department(admin, data)


@router.patch("/departments/{department_id}", response_model=GraphNode)
async def update_department(
    department_id: uuid.UUID, data: DepartmentUpdate, admin: Admin, graph: Service
) -> GraphNode:
    return await graph.update_department(admin, department_id, data)


@router.post("/people", response_model=GraphNode, status_code=201)
async def add_person(data: PersonNodeCreate, admin: Admin, graph: Service) -> GraphNode:
    return await graph.add_person(admin, data)


@router.put("/positions", status_code=204, response_model=None)
async def move_nodes(data: list[NodePosition], admin: Admin, graph: Service) -> None:
    await graph.move_nodes(admin, data)


@router.delete("/nodes/{node_id}", status_code=204, response_model=None)
async def delete_node(node_id: uuid.UUID, admin: Admin, graph: Service) -> None:
    await graph.delete_node(admin, node_id)


@router.post("/edges", response_model=GraphEdge, status_code=201)
async def create_edge(data: EdgeCreate, admin: Admin, graph: Service) -> GraphEdge:
    return await graph.create_edge(admin, data)


@router.patch("/edges/{edge_id}", response_model=GraphEdge)
async def update_edge(
    edge_id: uuid.UUID, data: EdgeUpdate, admin: Admin, graph: Service
) -> GraphEdge:
    return await graph.update_edge(admin, edge_id, data)


@router.delete("/edges/{edge_id}", status_code=204, response_model=None)
async def delete_edge(edge_id: uuid.UUID, admin: Admin, graph: Service) -> None:
    await graph.delete_edge(admin, edge_id)


@router.get("/relation-types", response_model=list[RelationType])
async def list_relation_types(_: Member, graph: Service) -> list[RelationType]:
    return await graph.relation_types()


@router.post("/relation-types", response_model=RelationType, status_code=201)
async def create_relation_type(
    data: RelationTypeCreate, admin: Admin, graph: Service
) -> RelationType:
    return await graph.create_relation_type(admin, data)


@router.patch("/relation-types/{type_id}", response_model=RelationType)
async def update_relation_type(
    type_id: uuid.UUID, data: RelationTypeUpdate, admin: Admin, graph: Service
) -> RelationType:
    return await graph.update_relation_type(admin, type_id, data)


@router.delete("/relation-types/{type_id}", status_code=204, response_model=None)
async def delete_relation_type(type_id: uuid.UUID, admin: Admin, graph: Service) -> None:
    await graph.delete_relation_type(admin, type_id)
