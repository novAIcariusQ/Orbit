"""Proposals in memory, with the anti-spam rules of the specification."""

from __future__ import annotations

import secrets
import time
import uuid
from collections import defaultdict

from app.api.errors import ApiError, already_decided, too_many_requests
from app.api.schemas.common import Page
from app.api.schemas.proposals import (
    ProposalCreate,
    ProposalCreated,
    ProposalDecision,
    ProposalDetail,
    ProposalForm,
    ProposalPublic,
    ProposalQuery,
    ProposalReview,
    ProposalSummary,
)
from app.core.config import get_settings
from app.services.auth import CurrentUser
from app.services.proposals import ProposalService
from devserver.backlog import DevBacklog
from devserver.store import Store, find, now, paginate

HOUR = 3600
AUDIT_ACTIONS = {"approved": "approve", "declined": "decline", "on_hold": "hold"}


class DevProposals(ProposalService):
    def __init__(self, store: Store, backlog: DevBacklog) -> None:
        self.store = store
        self.backlog = backlog
        self.forms: dict[str, float] = {}
        self.recent: dict[str, list[float]] = defaultdict(list)

    async def open_form(self) -> ProposalForm:
        token = secrets.token_urlsafe(16)
        self.forms[token] = time.monotonic()
        return ProposalForm(form_token=token)

    async def submit(self, data: ProposalCreate, client_ip: str) -> ProposalCreated:
        settings = get_settings()
        token = secrets.token_urlsafe(24)
        if data.website:
            return ProposalCreated(status_token=token)
        opened = self.forms.get(data.form_token)
        moment = time.monotonic()
        if opened is None or moment - opened < settings.proposal_min_fill_seconds:
            raise ApiError(400, "form_too_fast", "The form was sent too quickly")
        recent = [sent for sent in self.recent[client_ip] if moment - sent < HOUR]
        if len(recent) >= settings.proposal_rate_limit_per_hour:
            raise too_many_requests(int(HOUR - (moment - recent[0])) + 1)
        self.recent[client_ip] = [*recent, moment]
        proposal = ProposalDetail(
            id=uuid.uuid4(),
            **data.model_dump(exclude={"form_token", "website"}),
            status="new",
            created_at=now(),
            created_task_id=None,
            reviews=[],
        )
        self.store.proposals[proposal.id] = proposal
        self.store.proposal_tokens[token] = proposal.id
        self.store.record(
            None,
            "proposal",
            proposal.id,
            proposal.title,
            "create",
            after={"title": proposal.title},
        )
        return ProposalCreated(status_token=token)

    async def public_status(self, token: str) -> ProposalPublic:
        proposal = self.store.proposals.get(self.store.proposal_tokens.get(token))
        if proposal is None:
            raise ApiError(404, "link_invalid", "The link does not work")
        return ProposalPublic.model_validate(proposal)

    async def list_proposals(self, query: ProposalQuery) -> Page[ProposalSummary]:
        rows = [
            proposal
            for proposal in self.store.proposals.values()
            if (query.status is None or proposal.status == query.status)
            and (query.type is None or proposal.type == query.type)
        ]
        rows.sort(key=lambda proposal: proposal.created_at, reverse=True)
        return paginate(rows, query)

    async def get_proposal(self, proposal_id: uuid.UUID) -> ProposalDetail:
        return find(self.store.proposals, proposal_id, "Proposal")

    async def decide(
        self, admin: CurrentUser, proposal_id: uuid.UUID, data: ProposalDecision
    ) -> ProposalDetail:
        proposal = find(self.store.proposals, proposal_id, "Proposal")
        if proposal.status != data.expected_status:
            raise already_decided(proposal)
        creates_task = (
            data.to_status == "approved"
            and proposal.type == "task"
            and proposal.created_task_id is None
        )
        if creates_task:
            if data.task is None:
                raise ApiError(422, "task_required", "Send the task to create", field="task")
            task = await self.backlog.create_task(admin, data.task)
            proposal.created_task_id = task.id
        before, proposal.status = proposal.status, data.to_status
        proposal.reviews.append(
            ProposalReview(
                id=uuid.uuid4(),
                from_status=before,
                to_status=data.to_status,
                comment=data.comment,
                admin_name=self.store.account_name(admin.id),
                created_at=now(),
            )
        )
        self.store.record(
            admin,
            "proposal",
            proposal_id,
            proposal.title,
            AUDIT_ACTIONS[data.to_status],
            before={"status": before},
            after={"status": data.to_status},
        )
        return proposal
