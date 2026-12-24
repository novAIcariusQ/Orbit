"""GitHub settings, source exclusions and manual synchronisation."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.api.schemas.admin import GithubOrganization, GithubSettings, GithubSource, SyncError
from app.api.schemas.common import Page, PageQuery
from app.core.config import get_settings
from app.core.jobs import enqueue
from app.core.redis import redis_client
from app.models import GitHubSyncError, Org, Project, Repo
from app.services.auth import CurrentUser
from app.services.base import Service
from app.services.product import audit, page_rows, result_page, row

SYNC_LOCK = "orbit:github:sync:running"
SYNC_JOB = "orbit:github:manual-sync"


class GithubService(Service):
    async def settings(self) -> GithubSettings:
        orgs = await self.session.scalars(select(Org).order_by(Org.login))
        repos = list(
            await self.session.scalars(select(Repo).where(Repo.is_available).order_by(Repo.name))
        )
        projects = list(
            await self.session.scalars(
                select(Project).where(Project.is_available).order_by(Project.title)
            )
        )
        organizations = [
            GithubOrganization(
                id=org.id,
                login=org.login,
                webhook_status=org.webhook_status,
                webhook_last_at=org.webhook_last_at,
                last_synced_at=org.last_synced_at,
                repositories=[
                    GithubSource.model_validate(repo)
                    for repo in repos
                    if repo.organization_id == org.id
                ],
                projects=[
                    GithubSource(id=project.id, name=project.title, is_excluded=project.is_excluded)
                    for project in projects
                    if project.organization_id == org.id
                ],
            )
            for org in orgs
        ]
        slug = get_settings().github_app_slug
        running = await redis_client.exists(SYNC_LOCK, f"arq:job:{SYNC_JOB}")
        return GithubSettings(
            install_url=f"https://github.com/apps/{slug}/installations/new" if slug else None,
            sync_running=bool(running),
            organizations=organizations,
        )

    async def exclude_repository(
        self,
        admin: CurrentUser,
        repository_id: uuid.UUID,
        is_excluded: bool,
    ) -> GithubSource:
        repository = await row(self.session, Repo, repository_id)
        before = repository.is_excluded
        repository.is_excluded = is_excluded
        if before and not is_excluded:
            repository.last_synced_at = None
        await audit(
            self.session,
            admin,
            "repository",
            repository,
            repository.name,
            "update",
            before={"is_excluded": before},
            after={"is_excluded": is_excluded},
        )
        await self.session.commit()
        return GithubSource.model_validate(repository)

    async def exclude_project(
        self,
        admin: CurrentUser,
        project_id: uuid.UUID,
        is_excluded: bool,
    ) -> GithubSource:
        project = await row(self.session, Project, project_id)
        before = project.is_excluded
        project.is_excluded = is_excluded
        await audit(
            self.session,
            admin,
            "project",
            project,
            project.title,
            "update",
            before={"is_excluded": before},
            after={"is_excluded": is_excluded},
        )
        await self.session.commit()
        return GithubSource(id=project.id, name=project.title, is_excluded=project.is_excluded)

    async def start_sync(self, admin: CurrentUser) -> None:
        await enqueue("sync_github", job_id=SYNC_JOB)

    async def sync_errors(self, query: PageQuery) -> Page[SyncError]:
        records, total = await page_rows(
            self.session,
            select(GitHubSyncError).order_by(
                GitHubSyncError.created_at.desc(), GitHubSyncError.id.desc()
            ),
            query,
        )
        return result_page([SyncError.model_validate(record) for record in records], total, query)
