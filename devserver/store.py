"""In-memory data. Rows are the response models themselves."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, TypeVar

from app.api.errors import not_found
from app.api.schemas.admin import Account, AuditEntry, GithubOrganization, SyncError
from app.api.schemas.backlog import (
    Comment,
    Label,
    Milestone,
    ProjectField,
    ProjectRef,
    RepositoryRef,
    TaskDetail,
    TaskEvent,
)
from app.api.schemas.common import Page, PageQuery, PersonRef
from app.api.schemas.graph import GraphEdge, GraphNode, RelationType
from app.api.schemas.people import DepartmentRef, Person
from app.api.schemas.proposals import ProposalDetail
from app.api.schemas.sharing import ShareLink
from app.services.auth import CurrentUser

Row = TypeVar("Row")


def now() -> datetime:
    return datetime.now(UTC)


@dataclass
class Credentials:
    """What an account needs to sign in, next to its public Account row."""

    person_id: uuid.UUID | None = None
    locale: str = "en"
    login: str | None = None
    password: str | None = None
    totp_enabled: bool = False


@dataclass
class Store:
    accounts: dict[uuid.UUID, Account] = field(default_factory=dict)
    credentials: dict[uuid.UUID, Credentials] = field(default_factory=dict)
    sessions: dict[str, uuid.UUID] = field(default_factory=dict)

    organizations: dict[uuid.UUID, GithubOrganization] = field(default_factory=dict)
    repositories: dict[uuid.UUID, RepositoryRef] = field(default_factory=dict)
    projects: dict[uuid.UUID, ProjectRef] = field(default_factory=dict)
    project_fields: dict[uuid.UUID, list[ProjectField]] = field(default_factory=dict)
    labels: dict[uuid.UUID, list[Label]] = field(default_factory=dict)
    milestones: dict[uuid.UUID, list[Milestone]] = field(default_factory=dict)
    sync_errors: list[SyncError] = field(default_factory=list)
    sync_started_at: datetime | None = None

    tasks: dict[uuid.UUID, TaskDetail] = field(default_factory=dict)
    comments: dict[uuid.UUID, list[Comment]] = field(default_factory=dict)
    events: dict[uuid.UUID, list[TaskEvent]] = field(default_factory=dict)
    links: dict[str, ShareLink] = field(default_factory=dict)

    people: dict[uuid.UUID, Person] = field(default_factory=dict)
    proposals: dict[uuid.UUID, ProposalDetail] = field(default_factory=dict)
    proposal_tokens: dict[str, uuid.UUID] = field(default_factory=dict)

    nodes: dict[uuid.UUID, GraphNode] = field(default_factory=dict)
    edges: dict[uuid.UUID, GraphEdge] = field(default_factory=dict)
    relation_types: dict[uuid.UUID, RelationType] = field(default_factory=dict)

    audit: list[AuditEntry] = field(default_factory=list)

    def person_ref(self, person_id: uuid.UUID) -> PersonRef:
        return PersonRef.model_validate(find(self.people, person_id, "Person"))

    def account_name(self, account_id: uuid.UUID) -> str:
        account = self.accounts.get(account_id)
        if account is None:
            return "deleted account"
        person_id = self.credentials[account_id].person_id
        if person_id in self.people:
            return self.people[person_id].name
        return account.github_login or account.email or "account"

    def node_name(self, node_id: uuid.UUID) -> str:
        node = self.nodes[node_id]
        return (node.person or node.department).name

    def departments(self) -> list[DepartmentRef]:
        found = [node.department for node in self.nodes.values() if node.department]
        return sorted(
            (DepartmentRef(id=item.id, name=item.name) for item in found),
            key=lambda item: item.name,
        )

    def record(
        self,
        user: CurrentUser | None,
        entity: str,
        entity_id: uuid.UUID,
        label: str,
        action: str,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
    ) -> None:
        self.audit.append(
            AuditEntry(
                id=len(self.audit) + 1,
                actor_id=user.id if user else None,
                actor_name=self.account_name(user.id) if user else None,
                entity=entity,
                entity_id=str(entity_id),
                entity_label=label,
                action=action,
                before=before,
                after=after,
                created_at=now(),
            )
        )

    def record_changes(
        self,
        user: CurrentUser,
        entity: str,
        entity_id: uuid.UUID,
        label: str,
        before: dict[str, Any],
        after: dict[str, Any],
    ) -> None:
        """An update, reduced to the values that differ. No difference, no entry."""
        changed = [name for name in after if after[name] != before[name]]
        if changed:
            old = {name: before[name] for name in changed}
            new = {name: after[name] for name in changed}
            self.record(user, entity, entity_id, label, "update", old, new)


def find(rows: dict[uuid.UUID, Row], row_id: uuid.UUID, what: str) -> Row:
    if row_id not in rows:
        raise not_found(what)
    return rows[row_id]


def paginate(rows: list[Any], query: PageQuery) -> Page[Any]:
    start = (query.page - 1) * query.page_size
    return Page(
        items=rows[start : start + query.page_size],
        total=len(rows),
        page=query.page,
        page_size=query.page_size,
    )
