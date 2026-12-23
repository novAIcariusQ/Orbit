"""Guest links and the guest page."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Admin, Member
from app.api.schemas.sharing import GuestTask, ShareLink, ShareLinkCreate, ShareLinkCreated
from app.services.sharing import SharingService

router = APIRouter(tags=["guest links"])
Service = Annotated[SharingService, Depends()]


@router.get("/guest/tasks/{token}", response_model=GuestTask)
async def open_guest_task(token: str, sharing: Service) -> GuestTask:
    return await sharing.open_task(token)


@router.get("/tasks/{task_id}/share-links", response_model=list[ShareLink])
async def list_task_links(task_id: uuid.UUID, _: Member, sharing: Service) -> list[ShareLink]:
    return await sharing.list_for_task(task_id)


@router.post("/tasks/{task_id}/share-links", response_model=ShareLinkCreated, status_code=201)
async def create_link(
    task_id: uuid.UUID, data: ShareLinkCreate, user: Member, sharing: Service
) -> ShareLinkCreated:
    return await sharing.create(user, task_id, data)


@router.get("/share-links", response_model=list[ShareLink])
async def list_active_links(_: Admin, sharing: Service) -> list[ShareLink]:
    return await sharing.list_active()


@router.delete("/share-links/{link_id}", status_code=204, response_model=None)
async def revoke_link(link_id: uuid.UUID, user: Member, sharing: Service) -> None:
    await sharing.revoke(user, link_id)
