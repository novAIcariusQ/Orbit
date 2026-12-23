"""Proposals: public form and status, admin review."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import Admin
from app.api.schemas.common import Page
from app.api.schemas.proposals import (
    ProposalCreate,
    ProposalCreated,
    ProposalDecision,
    ProposalDetail,
    ProposalForm,
    ProposalPublic,
    ProposalQuery,
    ProposalSummary,
)
from app.services.proposals import ProposalService

router = APIRouter(prefix="/proposals", tags=["proposals"])
Service = Annotated[ProposalService, Depends()]


@router.get("/form", response_model=ProposalForm)
async def open_form(proposals: Service) -> ProposalForm:
    return await proposals.open_form()


@router.post("", response_model=ProposalCreated, status_code=201)
async def submit(data: ProposalCreate, request: Request, proposals: Service) -> ProposalCreated:
    return await proposals.submit(data, request.client.host if request.client else "")


@router.get("/status/{token}", response_model=ProposalPublic)
async def read_public_status(token: str, proposals: Service) -> ProposalPublic:
    return await proposals.public_status(token)


@router.get("", response_model=Page[ProposalSummary])
async def list_proposals(
    query: Annotated[ProposalQuery, Query()], _: Admin, proposals: Service
) -> Page[ProposalSummary]:
    return await proposals.list_proposals(query)


@router.get("/{proposal_id}", response_model=ProposalDetail)
async def read_proposal(proposal_id: uuid.UUID, _: Admin, proposals: Service) -> ProposalDetail:
    return await proposals.get_proposal(proposal_id)


@router.post("/{proposal_id}/decision", response_model=ProposalDetail)
async def decide(
    proposal_id: uuid.UUID, data: ProposalDecision, admin: Admin, proposals: Service
) -> ProposalDetail:
    """409 `already_decided` carries the fresh proposal in `current`."""
    return await proposals.decide(admin, proposal_id, data)
