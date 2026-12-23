"""GitHub settings in memory. A sync takes a few seconds and changes nothing."""

from __future__ import annotations

import uuid
from datetime import timedelta

from app.api.schemas.admin import GithubSettings, GithubSource, SyncError
from app.api.schemas.common import Page, PageQuery
from app.services.auth import CurrentUser
from app.services.github import GithubService
from devserver.store import Store, find, now, paginate

SYNC_TIME = timedelta(seconds=4)


class DevGithub(GithubService):
    def __init__(self, store: Store) -> None:
        self.store = store

    async def settings(self) -> GithubSettings:
        started = self.store.sync_started_at
        is_running = started is not None and now() - started < SYNC_TIME
        if started and not is_running:
            for organization in self.store.organizations.values():
                organization.last_synced_at = started + SYNC_TIME
        return GithubSettings(
            install_url="https://github.com/apps/orbit/installations/new",
            sync_running=is_running,
            organizations=list(self.store.organizations.values()),
        )

    def _exclude(
        self, admin: CurrentUser, kind: str, source_id: uuid.UUID, is_excluded: bool
    ) -> GithubSource:
        sources = {
            source.id: (organization, source)
            for organization in self.store.organizations.values()
            for source in getattr(organization, kind)
        }
        organization, source = find(sources, source_id, "Source")
        is_repository = kind == "repositories"
        before, source.is_excluded = source.is_excluded, is_excluded
        self.store.record(
            admin,
            "repository" if is_repository else "project",
            source_id,
            f"{organization.login}/{source.name}" if is_repository else source.name,
            "update",
            before={"is_excluded": before},
            after={"is_excluded": is_excluded},
        )
        return source

    async def exclude_repository(
        self, admin: CurrentUser, repository_id: uuid.UUID, is_excluded: bool
    ) -> GithubSource:
        return self._exclude(admin, "repositories", repository_id, is_excluded)

    async def exclude_project(
        self, admin: CurrentUser, project_id: uuid.UUID, is_excluded: bool
    ) -> GithubSource:
        return self._exclude(admin, "projects", project_id, is_excluded)

    async def start_sync(self, admin: CurrentUser) -> None:
        started = self.store.sync_started_at = now()
        for organization in self.store.organizations.values():
            self.store.record(
                admin,
                "organization",
                organization.id,
                organization.login,
                "update",
                after={"sync_started_at": started.isoformat()},
            )

    async def sync_errors(self, query: PageQuery) -> Page[SyncError]:
        rows = sorted(self.store.sync_errors, key=lambda row: row.created_at, reverse=True)
        return paginate(rows, query)
