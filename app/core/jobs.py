"""API-side entry point for ARQ jobs."""

from dataclasses import dataclass, field

from arq import create_pool
from arq.connections import RedisSettings

from app.core.config import get_settings


@dataclass(frozen=True)
class ProposalStatusMail:
    # ARQ logs the job arguments. Keep the token and address out of their repr.
    address: str = field(repr=False)
    token: str = field(repr=False)


@dataclass(frozen=True)
class LoginCodeMail:
    # ARQ logs the job arguments. Keep the code, token and address out of the repr.
    address: str = field(repr=False)
    code: str = field(repr=False)
    token: str = field(repr=False)


@dataclass(frozen=True)
class GitHubWebhook:
    # Job diagnostics can identify a delivery without recording the private body.
    payload: dict = field(repr=False)


def redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(get_settings().redis_url)


async def enqueue(job: str, *args, job_id: str | None = None) -> None:
    queue = await create_pool(redis_settings())
    try:
        await queue.enqueue_job(job, *args, _job_id=job_id)
    finally:
        await queue.aclose()
