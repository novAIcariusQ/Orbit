#!/usr/bin/env python
"""Fill the local PostgreSQL with a backlog for the acceptance run.

    python scripts/seed_backlog.py --count 5000 --reset

`--reset` clears the tasks table first; otherwise the script appends. The source
organisation and repository are created once and reused, so a repeat run is safe.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, func, select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import SessionLocal  # noqa: E402
from app.models import Org, Repo, Task  # noqa: E402

ORG_GITHUB_ID = 90000001
ORG_INSTALLATION_ID = 90000002
REPO_GITHUB_ID = 90000003

WORDS = ("api", "board", "github", "sync", "backend", "people", "roadmap", "proposal")
BATCH = 1000


def _now() -> datetime:
    return datetime.now(UTC)


async def _source(session) -> tuple[Org, Repo]:
    org = await session.scalar(select(Org).where(Org.github_id == ORG_GITHUB_ID))
    if org is None:
        org = Org(github_id=ORG_GITHUB_ID, installation_id=ORG_INSTALLATION_ID, login="orbit")
        session.add(org)
        await session.flush()
    repo = await session.scalar(select(Repo).where(Repo.github_id == REPO_GITHUB_ID))
    if repo is None:
        repo = Repo(github_id=REPO_GITHUB_ID, organization=org, name="orbit")
        session.add(repo)
        await session.flush()
    return org, repo


async def seed(count: int, reset: bool) -> int:
    async with SessionLocal() as session:
        org, repo = await _source(session)
        if reset:
            await session.execute(delete(Task))
        existing = await session.scalar(select(func.count()).select_from(Task)) or 0
        now = _now()
        added = 0
        for index in range(existing, existing + count):
            word = WORDS[index % len(WORDS)]
            session.add(
                Task(
                    github_id=f"seed-{index}",
                    organization=org,
                    repository=repo,
                    number=index + 1,
                    kind="issue",
                    title=f"Backlog task {index}: {word}",
                    body=f"Body of task {index} about {word}. Mentions GitHub sync and the board.",
                    state="open" if index % 5 else "closed",
                    created_at=now,
                    updated_at=now,
                )
            )
            added += 1
            if added % BATCH == 0:
                await session.flush()
        await session.commit()
    return added


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the local backlog")
    parser.add_argument("--count", type=int, default=5000)
    parser.add_argument("--reset", action="store_true", help="clear tasks first")
    args = parser.parse_args()
    added = asyncio.run(seed(args.count, args.reset))
    print(f"Seeded {added} tasks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
