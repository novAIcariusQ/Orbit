"""Proposals. Owner: Backend; the anti-spam checks belong to DevOps/Security."""

from __future__ import annotations

import uuid

from app.api.errors import not_implemented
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
from app.services.auth import CurrentUser
from app.services.base import Service


class ProposalService(Service):
    async def open_form(self) -> ProposalForm:
        """Sign the current time so `submit` can tell how long the form was open.

        The signed token lives in `app.security.antispam`; `submit` verifies it
        there together with the honeypot and the per-IP limit.
        """
        from app.security import antispam

        return ProposalForm(form_token=antispam.make_form_token())

    async def submit(self, data: ProposalCreate, client_ip: str) -> ProposalCreated:
        """Store the proposal and mail the status link when an address was given.

        Spam checks: a filled honeypot is answered like a success but not stored;
        under 3 seconds or a forged token raises ApiError(400, "form_too_fast", ...);
        the sixth proposal in an hour from one address raises `too_many_requests`.
        """
        raise not_implemented("ProposalService.submit")

    async def public_status(self, token: str) -> ProposalPublic:
        """Raise ApiError(404, "link_invalid", ...) for an unknown token."""
        raise not_implemented("ProposalService.public_status")

    async def list_proposals(self, query: ProposalQuery) -> Page[ProposalSummary]:
        """Newest first."""
        raise not_implemented("ProposalService.list_proposals")

    async def get_proposal(self, proposal_id: uuid.UUID) -> ProposalDetail:
        raise not_implemented("ProposalService.get_proposal")

    async def decide(
        self, admin: CurrentUser, proposal_id: uuid.UUID, data: ProposalDecision
    ) -> ProposalDetail:
        """Change the status and append to the history; any decision can be revised.

        First compare `data.expected_status` with the stored status, with the row
        locked, and raise `already_decided(current)` when they differ: nothing is
        created or stored then.

        Approving a `task` proposal creates the issue from `data.task` first and
        keeps its id in `created_task_id`; without `data.task` raise
        ApiError(422, "task_required", ..., field="task"). Approving it again later
        must not create a second issue.
        """
        raise not_implemented("ProposalService.decide")
