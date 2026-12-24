"""ARQ jobs for GitHub webhooks, reconciliation and proposal mail."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any

import httpx
from arq import Retry, cron, func
from redis.exceptions import LockNotOwnedError
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.api.errors import ApiError
from app.core.config import get_settings
from app.core.jobs import GitHubWebhook, LoginCodeMail, ProposalStatusMail, redis_settings
from app.core.redis import redis_client
from app.db.session import SessionLocal
from app.integrations.github import GitHub, RateLimited, repository_path
from app.models import GitHubSyncError, Org, Project, ProjectItem, Repo, Task, WebhookDelivery
from app.services.github import SYNC_LOCK
from app.services.github_sync import (
    refresh_project_item,
    store_issue,
    sync_members,
    sync_organization,
    sync_repo,
)

log = logging.getLogger("orbit.worker")


async def ping(ctx: dict[str, Any]) -> str:
    return "pong"


async def sync_error(source: str, message: str, installation_id: int | None = None) -> None:
    async with SessionLocal.begin() as session:
        session.add(GitHubSyncError(source=source, message=message))
        if installation_id is not None:
            org = await session.scalar(select(Org).where(Org.installation_id == installation_id))
            if org is not None:
                org.webhook_status = "failing"


def retry(ctx: dict, error: RateLimited) -> Retry:
    return Retry(defer=max(error.delay, min(900, 2 ** ctx.get("job_try", 1))))


async def sync_github(ctx: dict) -> None:
    if not get_settings().github_app_id:
        return
    lock = redis_client.lock(SYNC_LOCK, timeout=3600)
    if not await lock.acquire(blocking=False):
        return
    try:
        async with httpx.AsyncClient(timeout=20) as http:
            client = GitHub(http, background=True)
            async for installation in client.pages(
                "/app/installations?per_page=100", client.app_jwt()
            ):
                if installation.get("target_type") != "Organization" or installation.get(
                    "suspended_at"
                ):
                    continue
                await _sync_installation(client, installation)
    except RateLimited as error:
        raise retry(ctx, error) from error
    except Exception as error:
        await sync_error("GitHub reconciliation", str(error))
        raise
    finally:
        with suppress(LockNotOwnedError):
            await lock.release()


async def _sync_installation(client: GitHub, installation: dict) -> None:
    account = installation["account"]
    remote_id = account["id"]
    installation_id = installation["id"]
    async with SessionLocal() as session:
        statement = insert(Org).values(
            github_id=remote_id,
            installation_id=installation_id,
            login=account["login"],
        )
        result = await session.scalars(
            statement.on_conflict_do_update(
                index_elements=[Org.github_id],
                set_={"installation_id": installation_id, "login": account["login"]},
            ).returning(Org),
        )
        org = result.one()
        token = await client.token(installation_id)
        await session.commit()
        await sync_organization(client, session, org, token, commit_sources=True)
        await session.commit()


async def _apply_webhook(client: GitHub, session, org: Org, event: str, payload: dict) -> None:
    remote_repo = payload.get("repository") or {}
    repo = await session.scalar(select(Repo).where(Repo.github_id == remote_repo.get("id")))
    if event == "repository" and payload.get("action") in {"deleted", "transferred"}:
        if repo is not None:
            repo.is_available = False
        return
    if event == "installation" and payload.get("action") in {"deleted", "suspend"}:
        for model in (Repo, Project):
            for source in await session.scalars(
                select(model).where(model.organization_id == org.id)
            ):
                source.is_available = False
        return
    if repo is not None and (repo.is_excluded or not repo.is_available):
        return
    token = await client.token(org.installation_id)
    if event in {"issues", "issue_comment"} and repo is not None:
        issue = payload.get("issue") or {}
        if "pull_request" in issue:
            return
        if payload.get("action") == "deleted" and event == "issues":
            await session.execute(delete(Task).where(Task.github_id == issue.get("node_id")))
            return
        path = repository_path(org.login, repo.name)
        response = await client.request("GET", f"{path}/issues/{int(issue['number'])}", token)
        await store_issue(session, repo, response.json())
    elif event in {"member", "membership", "organization"}:
        await sync_members(client, session, org, token)
    elif event in {"label", "milestone"} and repo is not None:
        # Remote edits to a label or milestone can affect unchanged Issues.
        repo.last_synced_at = None
        await sync_repo(client, session, repo, token)
    elif event == "projects_v2_item":
        item_id = (payload.get("projects_v2_item") or {}).get("node_id")
        if item_id and payload.get("action") == "deleted":
            await session.execute(delete(ProjectItem).where(ProjectItem.github_id == item_id))
        elif item_id:
            await refresh_project_item(client, session, token, item_id, org.id)
    else:
        await sync_organization(client, session, org, token)


async def process_github_webhook(ctx: dict, delivery: str, event: str, job: GitHubWebhook) -> None:
    payload = job.payload
    installation = payload.get("installation") or {}
    installation_id = installation.get("id")
    if not isinstance(installation_id, int):
        return
    try:
        async with SessionLocal.begin() as session, httpx.AsyncClient(timeout=20) as http:
            inserted = await session.scalar(
                insert(WebhookDelivery)
                .values(id=delivery)
                .on_conflict_do_nothing()
                .returning(WebhookDelivery.id),
            )
            if inserted is None:
                return
            org = await session.scalar(select(Org).where(Org.installation_id == installation_id))
            if org is None:
                account = payload.get("organization") or installation.get("account") or {}
                if not account.get("login") or account.get("type") == "User":
                    return
                statement = insert(Org).values(
                    github_id=account["id"],
                    installation_id=installation_id,
                    login=account["login"],
                )
                org = await session.scalar(
                    statement.on_conflict_do_update(
                        index_elements=[Org.github_id],
                        set_={"installation_id": installation_id, "login": account["login"]},
                    ).returning(Org),
                )
            await _apply_webhook(GitHub(http, background=True), session, org, event, payload)
            org.webhook_last_at = datetime.now(UTC)
            org.webhook_status = "ok"
    except RateLimited as error:
        raise retry(ctx, error) from error
    except (ApiError, httpx.HTTPError, KeyError, ValueError) as error:
        await sync_error(f"GitHub webhook: {event}", str(error), installation_id)
        if ctx.get("job_try", 1) < 5:
            raise Retry(defer=2 ** ctx.get("job_try", 1)) from error
        raise


async def purge_webhook_deliveries(ctx: dict) -> None:
    async with SessionLocal.begin() as session:
        await session.execute(
            delete(WebhookDelivery).where(
                WebhookDelivery.created_at < datetime.now(UTC) - timedelta(days=30),
            ),
        )


def _send_proposal_status(address: str, token: str) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        raise RuntimeError("SMTP is not configured")
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = address
    message["Subject"] = "Orbit proposal status"
    message.set_content(f"View your proposal: https://{settings.domain}/p/{token}")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_starttls:
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


async def send_proposal_status(ctx: dict, mail: ProposalStatusMail) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        if settings.is_production:
            await sync_error("proposal email", "SMTP is not configured")
            raise RuntimeError("SMTP is not configured")
        # Development without a mail server: show the link, never fail the queue.
        log.warning(
            "proposal status for %s: https://%s/p/%s", mail.address, settings.domain, mail.token
        )
        return
    try:
        await asyncio.to_thread(_send_proposal_status, mail.address, mail.token)
    except OSError:
        attempt = ctx.get("job_try", 1)
        if attempt < 4:
            raise Retry(defer=30 * 2**attempt) from None
        await sync_error("proposal email", "SMTP delivery failed")
        raise RuntimeError("SMTP delivery failed") from None


def _send_login_code(address: str, code: str, token: str) -> None:
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = address
    message["Subject"] = "Orbit sign-in code"
    message.set_content(
        f"Your code: {code}\nOr open: https://{settings.domain}/login/email?token={token}"
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_starttls:
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


async def send_login_code(ctx: dict, mail: LoginCodeMail) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        if settings.is_production:
            await sync_error("login email", "SMTP is not configured")
            raise RuntimeError("SMTP is not configured")
        # Development without a mail server: print the code, never fail the queue.
        log.warning(
            "login code for %s: %s, link /login/email?token=%s", mail.address, mail.code, mail.token
        )
        return
    try:
        await asyncio.to_thread(_send_login_code, mail.address, mail.code, mail.token)
    except OSError:
        attempt = ctx.get("job_try", 1)
        if attempt < 4:
            raise Retry(defer=30 * 2**attempt) from None
        await sync_error("login email", "SMTP delivery failed")
        raise RuntimeError("SMTP delivery failed") from None


class WorkerSettings:
    functions = [
        ping,
        func(sync_github, timeout=3500),
        func(process_github_webhook, timeout=300),
        func(send_proposal_status, timeout=30, keep_result=0),
        func(send_login_code, timeout=30, keep_result=0),
    ]
    cron_jobs = [
        cron(sync_github, minute={0, 15, 30, 45}, run_at_startup=True, timeout=3500),
        cron(purge_webhook_deliveries, hour=3, minute=0),
    ]
    redis_settings = redis_settings()
    max_jobs = 10
    job_timeout = 300
    keep_result = 300
    max_tries = 8
