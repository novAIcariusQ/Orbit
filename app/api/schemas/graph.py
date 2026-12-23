"""The organisation graph (stage 2)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import Field

from app.api.schemas.common import ApiInput, ApiModel, PersonRef, ShortText

LineStyle = Literal["solid", "dashed", "thick"]


class RelationType(ApiModel):
    id: uuid.UUID
    name_en: str
    name_pt: str
    directed: bool
    line_style: LineStyle
    is_builtin: bool = Field(description="Built-in types cannot be deleted")


class RelationTypeCreate(ApiInput):
    name_en: ShortText
    name_pt: ShortText
    directed: bool = True
    line_style: LineStyle = "solid"


class RelationTypeUpdate(ApiInput):
    name_en: ShortText | None = None
    name_pt: ShortText | None = None
    directed: bool | None = None
    line_style: LineStyle | None = None


class Department(ApiModel):
    id: uuid.UUID
    name: str
    description: str | None
    parent_id: uuid.UUID | None
    head: PersonRef | None


class DepartmentCreate(ApiInput):
    name: ShortText
    description: str | None = Field(None, max_length=2000)
    parent_id: uuid.UUID | None = None
    head_person_id: uuid.UUID | None = None
    x: float = 0
    y: float = 0


class DepartmentUpdate(ApiInput):
    """Only the fields that were sent change."""

    name: ShortText | None = None
    description: str | None = Field(None, max_length=2000)
    parent_id: uuid.UUID | None = None
    head_person_id: uuid.UUID | None = None


class GraphNode(ApiModel):
    """Exactly one of `department` and `person` is filled, according to `kind`."""

    id: uuid.UUID
    kind: Literal["department", "person"]
    x: float
    y: float
    department: Department | None = None
    person: PersonRef | None = None
    department_ids: list[uuid.UUID] = Field(
        [], description="Departments on the card of the person; empty for a department node"
    )


class GraphEdge(ApiModel):
    id: uuid.UUID
    from_node_id: uuid.UUID
    to_node_id: uuid.UUID
    type_id: uuid.UUID
    description: str | None


class Graph(ApiModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    relation_types: list[RelationType]


class PersonNodeCreate(ApiInput):
    person_id: uuid.UUID
    x: float = 0
    y: float = 0


class NodePosition(ApiInput):
    id: uuid.UUID
    x: float
    y: float


class EdgeCreate(ApiInput):
    from_node_id: uuid.UUID
    to_node_id: uuid.UUID
    type_id: uuid.UUID
    description: str | None = Field(None, max_length=500)


class EdgeUpdate(ApiInput):
    type_id: uuid.UUID | None = None
    description: str | None = Field(None, max_length=500)
