"""The allowlist, the audit journal and guest links in memory."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import AsyncIterator

from app.api.errors import ApiError, not_found
from app.api.schemas.admin import Account, AccountCreate, AuditEntry, AuditQuery
from app.api.schemas.common import Page
from app.api.schemas.sharing import GuestTask, ShareLink, ShareLinkCreate, ShareLinkCreated
from app.services.access import AccessService, AuditService
from app.services.auth import CurrentUser
from app.services.sharing import SharingService
from devserver.store import Credentials, Store, find, now, paginate


class DevAccess(AccessService):
    def __init__(self, store: Store) -> None:
        self.store = store

    async def list_accounts(self) -> list[Account]:
        return sorted(self.store.accounts.values(), key=lambda row: row.created_at, reverse=True)

    async def allow(self, admin: CurrentUser, data: AccountCreate) -> Account:
        email = data.email.lower() if data.email else None
        for account in self.store.accounts.values():
            same_login = data.github_login and account.github_login == data.github_login
            if same_login or (email and account.email == email):
                raise ApiError(409, "already_exists", "Already on the allowlist")
        account = Account(
            id=uuid.uuid4(),
            github_login=data.github_login,
            email=email,
            role="member",
            is_active=True,
            last_login_at=None,
            created_at=now(),
        )
        person = next(
            (
                person
                for person in self.store.people.values()
                if (data.github_login and person.github_login == data.github_login)
                or (email and person.email == email)
            ),
            None,
        )
        if person:
            person.has_access = True
        self.store.accounts[account.id] = account
        self.store.credentials[account.id] = Credentials(person_id=person.id if person else None)
        self.store.record(
            admin,
            "user",
            account.id,
            self.store.account_name(account.id),
            "create",
            after=data.model_dump(exclude_none=True),
        )
        return account

    def _other_account(self, admin: CurrentUser, account_id: uuid.UUID) -> Account:
        if account_id == admin.id:
            raise ApiError(409, "own_account", "Administrators cannot lock themselves out")
        return find(self.store.accounts, account_id, "Account")

    def _set_person_access(self, account_id: uuid.UUID, has_access: bool) -> None:
        person = self.store.people.get(self.store.credentials[account_id].person_id)
        if person:
            person.has_access = has_access

    async def set_active(
        self, admin: CurrentUser, account_id: uuid.UUID, is_active: bool
    ) -> Account:
        account = self._other_account(admin, account_id)
        self.store.record(
            admin,
            "user",
            account_id,
            self.store.account_name(account_id),
            "update" if is_active else "disable",
            before={"is_active": account.is_active},
            after={"is_active": is_active},
        )
        account.is_active = is_active
        self._set_person_access(account_id, is_active)
        return account

    async def remove(self, admin: CurrentUser, account_id: uuid.UUID) -> None:
        account = self._other_account(admin, account_id)
        name = self.store.account_name(account_id)
        self._set_person_access(account_id, False)
        del self.store.accounts[account_id], self.store.credentials[account_id]
        self.store.record(
            admin,
            "user",
            account_id,
            name,
            "delete",
            before={"github_login": account.github_login, "email": account.email},
        )


class DevAudit(AuditService):
    def __init__(self, store: Store) -> None:
        self.store = store

    def _matching(self, query: AuditQuery) -> list[AuditEntry]:
        return [
            entry
            for entry in reversed(self.store.audit)
            if (query.actor is None or entry.actor_id == query.actor)
            and (query.entity is None or entry.entity == query.entity)
            and (query.created_from is None or entry.created_at >= query.created_from)
            and (query.created_before is None or entry.created_at < query.created_before)
        ]

    async def list_entries(self, query: AuditQuery) -> Page[AuditEntry]:
        return paginate(self._matching(query), query)

    async def entity_names(self) -> list[str]:
        return sorted({entry.entity for entry in self.store.audit})

    async def export_entries(self, query: AuditQuery) -> AsyncIterator[AuditEntry]:
        for entry in self._matching(query):
            yield entry


class DevSharing(SharingService):
    def __init__(self, store: Store) -> None:
        self.store = store

    async def create(
        self, user: CurrentUser, task_id: uuid.UUID, data: ShareLinkCreate
    ) -> ShareLinkCreated:
        task = find(self.store.tasks, task_id, "Task")
        token = secrets.token_urlsafe(24)
        link = ShareLink(
            id=uuid.uuid4(),
            task_id=task_id,
            task_title=task.title,
            created_by=user.id,
            created_by_name=self.store.account_name(user.id),
            show_comments=data.show_comments,
            expires_at=data.expires_at,
            created_at=now(),
            views=0,
        )
        self.store.links[token] = link
        self.store.record(
            user, "share_link", link.id, task.title, "create", after={"task": task.title}
        )
        return ShareLinkCreated(**link.model_dump(), token=token)

    async def list_active(self) -> list[ShareLink]:
        links = [
            link
            for link in self.store.links.values()
            if link.expires_at is None or link.expires_at > now()
        ]
        return sorted(links, key=lambda link: link.created_at, reverse=True)

    async def list_for_task(self, task_id: uuid.UUID) -> list[ShareLink]:
        return [link for link in await self.list_active() if link.task_id == task_id]

    async def revoke(self, user: CurrentUser, link_id: uuid.UUID) -> None:
        for token, link in self.store.links.items():
            if link.id == link_id:
                if not user.is_admin and link.created_by != user.id:
                    raise ApiError(403, "forbidden", "Only the author or an administrator")
                del self.store.links[token]
                self.store.record(user, "share_link", link_id, link.task_title, "revoke")
                return
        raise not_found("Link")

    async def open_task(self, token: str) -> GuestTask:
        link = self.store.links.get(token)
        expired = link and link.expires_at and link.expires_at <= now()
        if link is None or expired or link.task_id not in self.store.tasks:
            raise ApiError(404, "link_invalid", "The link does not work")
        link.views += 1
        task = self.store.tasks[link.task_id]
        return GuestTask(
            title=task.title,
            body=task.body,
            state=task.state,
            status=task.status,
            labels=task.labels,
            assignees=[person.name for person in task.assignees],
            updated_at=task.updated_at,
            comments=self.store.comments.get(task.id, []) if link.show_comments else None,
        )
