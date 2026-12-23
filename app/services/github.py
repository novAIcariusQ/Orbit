"""GitHub connection settings and synchronisation. Owner: Backend."""

from __future__ import annotations

import uuid

from app.api.errors import not_implemented
from app.api.schemas.admin import GithubSettings, GithubSource, SyncError
from app.api.schemas.common import Page, PageQuery
from app.services.auth import CurrentUser
from app.services.base import Service


class GithubService(Service):
    async def settings(self) -> GithubSettings:
        raise not_implemented("GithubService.settings")

    async def exclude_repository(
        self, admin: CurrentUser, repository_id: uuid.UUID, is_excluded: bool
    ) -> GithubSource:
        raise not_implemented("GithubService.exclude_repository")

    async def exclude_project(
        self, admin: CurrentUser, project_id: uuid.UUID, is_excluded: bool
    ) -> GithubSource:
        raise not_implemented("GithubService.exclude_project")

    async def start_sync(self, admin: CurrentUser) -> None:
        """Queue a sync and return. The page polls `settings` for `sync_running`."""
        raise not_implemented("GithubService.start_sync")

    async def sync_errors(self, query: PageQuery) -> Page[SyncError]:
        """Newest first."""
        raise not_implemented("GithubService.sync_errors")
