"""Administration: access, GitHub and the audit journal."""

from __future__ import annotations

import csv
import io
import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.deps import Admin
from app.api.schemas.admin import (
    Account,
    AccountCreate,
    AccountUpdate,
    AuditEntry,
    AuditQuery,
    GithubSettings,
    GithubSource,
    SourceUpdate,
    SyncError,
)
from app.api.schemas.common import Page, PageQuery
from app.services.access import AccessService, AuditService
from app.services.github import GithubService

router = APIRouter(prefix="/admin", tags=["admin"])
Access = Annotated[AccessService, Depends()]
Audit = Annotated[AuditService, Depends()]
Github = Annotated[GithubService, Depends()]

CSV_COLUMNS = [
    "created_at",
    "actor",
    "entity",
    "entity_id",
    "entity_label",
    "action",
    "before",
    "after",
]
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


@router.get("/accounts", response_model=list[Account])
async def list_accounts(_: Admin, access: Access) -> list[Account]:
    return await access.list_accounts()


@router.post("/accounts", response_model=Account, status_code=201)
async def allow_account(data: AccountCreate, admin: Admin, access: Access) -> Account:
    return await access.allow(admin, data)


@router.patch("/accounts/{account_id}", response_model=Account)
async def update_account(
    account_id: uuid.UUID, data: AccountUpdate, admin: Admin, access: Access
) -> Account:
    return await access.set_active(admin, account_id, data.is_active)


@router.delete("/accounts/{account_id}", status_code=204, response_model=None)
async def remove_account(account_id: uuid.UUID, admin: Admin, access: Access) -> None:
    await access.remove(admin, account_id)


@router.get("/github", response_model=GithubSettings)
async def read_github(_: Admin, github: Github) -> GithubSettings:
    return await github.settings()


@router.patch("/github/repositories/{repository_id}", response_model=GithubSource)
async def update_repository(
    repository_id: uuid.UUID, data: SourceUpdate, admin: Admin, github: Github
) -> GithubSource:
    return await github.exclude_repository(admin, repository_id, data.is_excluded)


@router.patch("/github/projects/{project_id}", response_model=GithubSource)
async def update_project(
    project_id: uuid.UUID, data: SourceUpdate, admin: Admin, github: Github
) -> GithubSource:
    return await github.exclude_project(admin, project_id, data.is_excluded)


@router.post("/github/sync", status_code=202, response_model=None)
async def start_sync(admin: Admin, github: Github) -> None:
    await github.start_sync(admin)


@router.get("/github/errors", response_model=Page[SyncError])
async def list_sync_errors(
    query: Annotated[PageQuery, Query()], _: Admin, github: Github
) -> Page[SyncError]:
    return await github.sync_errors(query)


@router.get("/audit", response_model=Page[AuditEntry])
async def list_audit(
    query: Annotated[AuditQuery, Query()], _: Admin, audit: Audit
) -> Page[AuditEntry]:
    return await audit.list_entries(query)


@router.get("/audit/entities", response_model=list[str])
async def list_audit_entities(_: Admin, audit: Audit) -> list[str]:
    return await audit.entity_names()


@router.get("/audit.csv", response_class=StreamingResponse)
async def export_audit(
    query: Annotated[AuditQuery, Query()], _: Admin, audit: Audit
) -> StreamingResponse:
    entries = audit.export_entries(query)
    # Read the first row now: an error after the headers would truncate the file.
    first = await anext(entries, None)
    return StreamingResponse(
        _csv_rows(first, entries),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="orbit-audit.csv"'},
    )


async def _csv_rows(
    first: AuditEntry | None, rest: AsyncIterator[AuditEntry]
) -> AsyncIterator[str]:
    # The byte order mark makes Excel read the file as UTF-8.
    yield "\ufeff" + _csv_line(CSV_COLUMNS)
    if first is None:
        return
    yield _csv_line(_csv_cells(first))
    async for entry in rest:
        yield _csv_line(_csv_cells(entry))


def _csv_cells(entry: AuditEntry) -> list[str]:
    return [
        entry.created_at.isoformat(),
        entry.actor_name or "",
        entry.entity,
        entry.entity_id,
        entry.entity_label or "",
        entry.action,
        json.dumps(entry.before, ensure_ascii=False) if entry.before else "",
        json.dumps(entry.after, ensure_ascii=False) if entry.after else "",
    ]


def _csv_line(cells: list[str]) -> str:
    """A cell that starts like a formula gets a quote, so a spreadsheet won't run it."""
    buffer = io.StringIO()
    csv.writer(buffer).writerow(
        [f"'{cell}" if cell.startswith(FORMULA_STARTS) else cell for cell in cells]
    )
    return buffer.getvalue()
