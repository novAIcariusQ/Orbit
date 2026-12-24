"""Store public proposals and serialise review decisions."""

from __future__ import annotations

import hmac
import logging
import uuid
from datetime import UTC, datetime

from redis.exceptions import RedisError
from sqlalchemy import select

from app.api.errors import ApiError, already_decided, not_found, too_many_requests
from app.api.schemas import proposals as schema
from app.api.schemas.common import Page
from app.core.config import get_settings
from app.core.jobs import ProposalStatusMail, enqueue
from app.models import Proposal, ProposalReview
from app.security import antispam, tokens
from app.services.auth import CurrentUser
from app.services.backlog import BacklogService
from app.services.base import Service
from app.services.product import actor_name, audit, page_rows, result_page, row

log = logging.getLogger("orbit")


def sign(value: str) -> str:
    return hmac.digest(get_settings().secret_key.encode(), value.encode(), "sha256").hex()


class ProposalService(Service):
    async def open_form(self) -> schema.ProposalForm:
        return schema.ProposalForm(form_token=antispam.make_form_token())

    async def submit(self, data: schema.ProposalCreate, client_ip: str) -> schema.ProposalCreated:
        if antispam.honeypot_filled(data.website):
            return schema.ProposalCreated(status_token=tokens.random_token())

        elapsed = antispam.elapsed_since_form_token(data.form_token)
        if elapsed is None or elapsed < get_settings().proposal_min_fill_seconds:
            raise ApiError(400, "form_too_fast", "The form token is invalid or too recent")

        allowed, retry_after = await antispam.register_proposal(client_ip)
        if not allowed:
            raise too_many_requests(retry_after)

        token = tokens.random_token()
        result = schema.ProposalCreated(status_token=token)
        proposal = Proposal(
            **data.model_dump(exclude={"website", "form_token"}),
            status_token_hash=tokens.sha256_hex(token),
            ip_hash=sign("ip:" + client_ip),
        )
        self.session.add(proposal)
        await audit(
            self.session,
            None,
            "proposal",
            proposal,
            proposal.title,
            "create",
            after={"title": proposal.title},
        )
        await self.session.commit()
        if proposal.author_email:
            try:
                await enqueue(
                    "send_proposal_status", ProposalStatusMail(proposal.author_email, token)
                )
            except RedisError:
                log.error("Unable to queue status email for proposal %s", proposal.id)
        return result

    async def public_status(self, token: str) -> schema.ProposalPublic:
        proposal = await self.session.scalar(
            select(Proposal).where(Proposal.status_token_hash == tokens.sha256_hex(token)),
        )
        if proposal is None:
            raise ApiError(404, "link_invalid", "The link does not work")
        return schema.ProposalPublic.model_validate(proposal)

    async def list_proposals(self, query: schema.ProposalQuery) -> Page[schema.ProposalSummary]:
        statement = select(Proposal)
        if query.status:
            statement = statement.where(Proposal.status == query.status)
        if query.type:
            statement = statement.where(Proposal.type == query.type)
        proposals, total = await page_rows(
            self.session,
            statement.order_by(Proposal.created_at.desc(), Proposal.id.desc()),
            query,
        )
        return result_page(
            [schema.ProposalSummary.model_validate(proposal) for proposal in proposals],
            total,
            query,
        )

    async def get_proposal(self, proposal_id: uuid.UUID) -> schema.ProposalDetail:
        return schema.ProposalDetail.model_validate(await row(self.session, Proposal, proposal_id))

    async def decide(
        self,
        admin: CurrentUser,
        proposal_id: uuid.UUID,
        data: schema.ProposalDecision,
    ) -> schema.ProposalDetail:
        proposal = await self.session.scalar(
            select(Proposal)
            .where(Proposal.id == proposal_id)
            .with_for_update(of=Proposal)
            .execution_options(populate_existing=True),
        )
        if proposal is None:
            raise not_found("Proposal")
        if proposal.status != data.expected_status:
            raise already_decided(schema.ProposalDetail.model_validate(proposal))
        if (
            data.to_status == "approved"
            and proposal.type == "task"
            and proposal.created_task_id is None
        ):
            if data.task is None:
                raise ApiError(422, "task_required", "Send the task to create", field="task")
            task = await BacklogService(self.session)._create_issue(admin, data.task, commit=False)
            proposal.created_task_id = task.id
        old_status = proposal.status
        proposal.status = data.to_status
        proposal.reviews.append(
            ProposalReview(
                admin_id=admin.id,
                admin_name=await actor_name(self.session, admin),
                created_at=datetime.now(UTC),
                from_status=old_status,
                to_status=data.to_status,
                comment=data.comment,
            )
        )
        actions = {"approved": "approve", "declined": "decline", "on_hold": "hold"}
        await audit(
            self.session,
            admin,
            "proposal",
            proposal,
            proposal.title,
            actions[data.to_status],
            before={"status": old_status},
            after={"status": proposal.status},
        )
        output = schema.ProposalDetail.model_validate(proposal)
        await self.session.commit()
        return output
