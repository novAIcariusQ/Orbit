"""Persistent backlog, people, proposals and organisation graph."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Identity:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class Org(Identity, Base):
    __tablename__ = "orgs"

    github_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    installation_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    login: Mapped[str] = mapped_column(String(100))
    webhook_last_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    webhook_status: Mapped[str] = mapped_column(String(10), default="never")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Repo(Identity, Base):
    __tablename__ = "repos"

    github_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id"), index=True)
    organization: Mapped[Org] = relationship(lazy="joined")
    name: Mapped[str] = mapped_column(String(100))
    is_excluded: Mapped[bool] = mapped_column(default=False)
    is_available: Mapped[bool] = mapped_column(default=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    labels: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    milestones: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class Project(Identity, Base):
    __tablename__ = "projects"

    github_id: Mapped[str] = mapped_column(Text, unique=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id"), index=True)
    organization: Mapped[Org] = relationship(lazy="joined")
    title: Mapped[str] = mapped_column(Text)
    is_excluded: Mapped[bool] = mapped_column(default=False)
    is_available: Mapped[bool] = mapped_column(default=True)
    fields: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class Person(Identity, Base):
    __tablename__ = "persons"

    name: Mapped[str] = mapped_column(Text)
    github_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    github_login: Mapped[str | None] = mapped_column(String(39), unique=True)
    email: Mapped[str | None] = mapped_column(String(320))
    telegram: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str | None] = mapped_column(String(120))
    skills: Mapped[list[str]] = mapped_column(JSONB, default=list)
    avatar_url: Mapped[str | None] = mapped_column(Text)
    assignment_slug: Mapped[str | None] = mapped_column(String(41), unique=True)
    organizations: Mapped[list[int]] = mapped_column(JSONB, default=list)
    departments: Mapped[list[Department]] = relationship(
        secondary="person_departments",
        lazy="selectin",
    )


class Task(Identity, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("repo_id", "number", name="uq_tasks_repo_number"),
        Index("ix_tasks_search", "search_vector", postgresql_using="gin"),
        Index("ix_tasks_repo_updated", "repo_id", "updated_at"),
    )

    github_id: Mapped[str] = mapped_column(Text, unique=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id"), index=True)
    organization: Mapped[Org] = relationship(lazy="joined")
    repo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("repos.id"))
    repository: Mapped[Repo | None] = relationship(lazy="joined")
    number: Mapped[int | None]
    kind: Mapped[str] = mapped_column(String(5), default="issue")
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String(6), index=True)
    author: Mapped[str | None] = mapped_column(Text)
    github_url: Mapped[str | None] = mapped_column(Text)
    comments_count: Mapped[int] = mapped_column(default=0)
    labels: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    label_keys: Mapped[list[str]] = mapped_column(JSONB, default=list)
    milestone: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    milestone_key: Mapped[str | None] = mapped_column(String(12))
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple'::regconfig, ((title || ' '::text) || body))", persisted=True
        ),
    )
    github_assignees: Mapped[list[str]] = mapped_column(JSONB, default=list)
    raw_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    assignees: Mapped[list[Person]] = relationship(
        secondary="task_assignments",
        lazy="selectin",
        viewonly=True,
        order_by=Person.name,
    )
    project_items: Mapped[list[ProjectItem]] = relationship(
        lazy="selectin",
        order_by="ProjectItem.id",
        cascade="all, delete-orphan",
    )


class ProjectItem(Identity, Base):
    __tablename__ = "project_items"

    github_id: Mapped[str] = mapped_column(Text, unique=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    project: Mapped[Project] = relationship(lazy="joined")
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    values: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status_key: Mapped[str | None] = mapped_column(String(12), index=True)


class TaskAssignment(Base):
    __tablename__ = "task_assignments"

    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"),
        primary_key=True,
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("persons.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    source: Mapped[str] = mapped_column(String(8))


class Proposal(Identity, Base):
    __tablename__ = "proposals"

    type: Mapped[str] = mapped_column(String(16), index=True)
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    author_name: Mapped[str | None] = mapped_column(String(60))
    author_email: Mapped[str | None] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(String(8), default="new", index=True)
    status_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    ip_hash: Mapped[str] = mapped_column(String(64))
    created_task_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="SET NULL"),
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviews: Mapped[list[ProposalReview]] = relationship(
        lazy="selectin",
        order_by="(ProposalReview.created_at, ProposalReview.id)",
    )


class ProposalReview(Identity, Base):
    __tablename__ = "proposal_reviews"

    proposal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("proposals.id", ondelete="CASCADE"),
        index=True,
    )
    admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    admin_name: Mapped[str] = mapped_column(Text)
    from_status: Mapped[str] = mapped_column(String(8))
    to_status: Mapped[str] = mapped_column(String(8))
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Department(Identity, Base):
    __tablename__ = "departments"

    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    head_person_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("persons.id", ondelete="SET NULL"),
    )
    head: Mapped[Person | None] = relationship(lazy="joined")


class PersonDepartment(Base):
    __tablename__ = "person_departments"

    person_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("persons.id", ondelete="CASCADE"),
        primary_key=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class RelationType(Identity, Base):
    __tablename__ = "relation_types"

    name_en: Mapped[str] = mapped_column(String(120))
    name_pt: Mapped[str] = mapped_column(String(120))
    directed: Mapped[bool]
    line_style: Mapped[str] = mapped_column(String(6))
    is_builtin: Mapped[bool] = mapped_column(default=False)


class GraphNode(Identity, Base):
    __tablename__ = "graph_nodes"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NULL) <> (person_id IS NULL)",
            name="one_reference",
        ),
    )

    x: Mapped[float]
    y: Mapped[float]
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"),
        unique=True,
    )
    department: Mapped[Department | None] = relationship(lazy="joined")
    person_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("persons.id", ondelete="CASCADE"),
        unique=True,
    )
    person: Mapped[Person | None] = relationship(lazy="joined")


class GraphEdge(Identity, Base):
    __tablename__ = "graph_edges"

    from_node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("graph_nodes.id", ondelete="CASCADE"),
        index=True,
    )
    to_node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("graph_nodes.id", ondelete="CASCADE"),
        index=True,
    )
    type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("relation_types.id"), index=True)
    relation_type: Mapped[RelationType] = relationship(lazy="joined")
    description: Mapped[str | None] = mapped_column(Text)


class GitHubSyncError(Identity, Base):
    __tablename__ = "github_sync_errors"

    source: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )


class WebhookDelivery(Base):
    __tablename__ = "github_webhook_deliveries"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
