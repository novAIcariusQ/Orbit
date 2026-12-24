"""Integration coverage for the real product services and the webhook boundary."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import func, insert, select

from app.api.errors import ApiError
from app.api.schemas.backlog import (
    CommentCreate,
    ProjectItemUpdate,
    TaskCreate,
    TaskQuery,
    TaskUpdate,
)
from app.api.schemas.graph import DepartmentCreate, DepartmentUpdate, NodePosition
from app.api.schemas.people import PersonCreate
from app.api.schemas.proposals import ProposalCreate, ProposalDecision
from app.core.config import get_settings
from app.core.jobs import GitHubWebhook
from app.db.session import SessionLocal, engine, get_session
from app.models import AuditLog, Org, Person, Project, Proposal, Repo, Task, User
from app.security import antispam
from app.services.auth import CurrentUser
from app.services.backlog import BacklogService
from app.services.github_sync import github_uuid, named_values, store_issue, store_item
from app.services.graph import GraphService
from app.services.people import PeopleService
from app.services.proposals import ProposalService


@pytest.fixture
async def database():
    if not os.getenv("ORBIT_PRODUCT_INTEGRATION"):
        pytest.skip("Set ORBIT_PRODUCT_INTEGRATION=1 with a migrated isolated database")
    await engine.dispose()
    connection = await engine.connect()
    transaction = await connection.begin()
    async with SessionLocal(bind=connection, join_transaction_mode="create_savepoint") as session:
        try:
            yield session
        finally:
            await session.rollback()
    await transaction.rollback()
    await connection.close()
    await engine.dispose()


@pytest.fixture
async def product(database):
    org = Org(github_id=10001, installation_id=10002, login="orbit-test")
    repo = Repo(github_id=10003, organization=org, name="example")
    admin = User(role="admin", login="test-admin")
    project = Project(
        github_id="PVT_test",
        organization=org,
        title="Roadmap",
        fields=[
            {
                "id": "status",
                "name": "Status",
                "type": "single_select",
                "options": [{"id": "todo", "name": "Todo"}, {"id": "done", "name": "Done"}],
            }
        ],
    )
    database.add_all([org, repo, admin, project])
    await database.flush()
    actor = CurrentUser(admin.id, "admin", "en", True, None, None, None, "test-user-token")
    return repo, project, actor


def sample_issue(number: int = 1) -> dict:
    return {
        "node_id": f"I_{number}",
        "number": number,
        "title": "Searchable Orbit task",
        "body": "Track requirements",
        "state": "open",
        "labels": [],
        "assignees": [],
        "created_at": "2026-12-22T12:00:00Z",
        "updated_at": "2026-12-22T12:00:00Z",
    }


async def test_real_backlog_people_and_graph(database, product):
    repo, project, actor = product
    graph = GraphService(database)
    parent = await graph.create_department(actor, DepartmentCreate(name="Engineering"))
    child = await graph.create_department(
        actor,
        DepartmentCreate(name="Platform", parent_id=parent.department.id),
    )
    with pytest.raises(ApiError, match="cycle"):
        await graph.update_department(
            actor,
            parent.department.id,
            DepartmentUpdate(parent_id=child.department.id),
        )
    people = PeopleService(database)
    person = await people.create_person(
        actor,
        PersonCreate(name="Ana", skills=["Python"], department_ids=[child.department.id]),
    )
    model = await database.get(Person, person.id)
    data = sample_issue()
    data["labels"] = [{"id": 5, "name": f"assignee:{model.assignment_slug}"}]
    task = await store_issue(database, repo, data)
    item = await store_item(database, project, task, "PVTI_1", {"status": "todo"})
    await database.commit()
    backlog = BacklogService(database)
    found = await backlog.list_tasks(TaskQuery(q="searchable", assignee=[person.id]))
    assert [task.id for task in found.items] == [task.id]
    assert found.items[0].labels == []
    assert (await backlog.board(project.id)).columns[0].cards.items[0].item_id == item.id
    assert (await people.get_person(person.id)).tasks[0].id == task.id
    await graph.move_nodes(actor, [NodePosition(id=child.id, x=1, y=2)])
    assert next(node for node in (await graph.graph()).nodes if node.id == child.id).x == 1
    data["labels"] = []
    data["updated_at"] = "2026-12-22T12:00:01Z"
    await store_issue(database, repo, data)
    await database.commit()
    assert (await backlog.list_tasks(TaskQuery(assignee=[person.id]))).total == 0


async def test_github_writes_and_both_conflicts(database, product, monkeypatch):
    repo, project, actor = product
    remote = sample_issue()
    status = "todo"
    seen = []
    real_client = httpx.AsyncClient

    def github(request):
        nonlocal status
        assert request.headers["authorization"] == "Bearer test-user-token"
        seen.append((request.method, request.url.path))
        if request.url.path.endswith("/issues") and request.method == "POST":
            return httpx.Response(201, json=remote)
        if request.url.path.endswith("/issues/1"):
            return httpx.Response(200, json=remote)
        if request.url.path == "/graphql":
            query = json.loads(request.content)
            if "updateProjectV2ItemFieldValue" in query["query"]:
                status = query["variables"]["input"]["value"]["singleSelectOptionId"]
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "updateProjectV2ItemFieldValue": {"projectV2Item": {"id": "PVTI_1"}}
                        }
                    },
                )
            return httpx.Response(
                200,
                json={
                    "data": {
                        "node": {
                            "fieldValues": {
                                "nodes": [{"optionId": status, "field": {"id": "status"}}],
                                "pageInfo": {"hasNextPage": False},
                            }
                        }
                    }
                },
            )
        raise AssertionError(str(request.url))

    monkeypatch.setattr(
        "app.services.backlog.httpx.AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(github), **kw),
    )
    backlog = BacklogService(database)
    task = await backlog.create_task(
        actor, TaskCreate(repository_id=repo.id, title=remote["title"])
    )
    task_row = await database.get(Task, task.id)
    item = await store_item(database, project, task_row, "PVTI_1", {"status": "todo"})
    await database.commit()
    with pytest.raises(ApiError) as changed:
        await backlog.update_project_item(
            actor,
            item.id,
            ProjectItemUpdate(field_id="status", expected_value="stale", value="done"),
        )
    assert changed.value.status == 409
    updated = await backlog.update_project_item(
        actor,
        item.id,
        ProjectItemUpdate(field_id="status", expected_value="todo", value="done"),
    )
    assert updated.values == {"status": "done"}
    remote["updated_at"] = "2026-12-22T12:01:00Z"
    remote["title"] = "Changed upstream"
    with pytest.raises(ApiError) as changed:
        await backlog.update_task(
            actor,
            task.id,
            TaskUpdate(expected_updated_at=task.updated_at, title="Stale"),
        )
    assert changed.value.status == 409
    assert changed.value.payload["current"].title == "Changed upstream"
    assert ("PATCH", "/repos/orbit-test/example/issues/1") not in seen


@pytest.fixture
async def valid_form(database, monkeypatch):
    cache = Redis.from_url(get_settings().redis_url, decode_responses=True)
    monkeypatch.setattr(antispam, "redis_client", cache)
    opened = int(time.time())
    monkeypatch.setattr(antispam, "time", SimpleNamespace(time=lambda: opened))
    token = (await ProposalService(database).open_form()).form_token
    opened += get_settings().proposal_min_fill_seconds
    try:
        yield token
    finally:
        await cache.aclose()


async def test_public_proposal_guard(database, monkeypatch):
    from app.main import app

    cache = Redis.from_url(get_settings().redis_url, decode_responses=True)
    monkeypatch.setattr(antispam, "redis_client", cache)
    monkeypatch.setitem(app.dependency_overrides, get_session, lambda: database)
    now = int(time.time())
    monkeypatch.setattr(antispam, "time", SimpleNamespace(time=lambda: now))
    address = "192.0.2.1"
    transport = httpx.ASGITransport(app=app, client=(address, 1234))
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test", headers={"X-Orbit-Request": "1"}
        ) as client:
            form = await client.get("/api/proposals/form")
            token = form.json()["form_token"]
            data = {"type": "idea", "title": "Example", "body": "Text", "form_token": token}
            fake = await client.post("/api/proposals", json={**data, "website": "spam"})
            assert fake.status_code == 201
            assert (
                await client.get("/api/proposals/status/" + fake.json()["status_token"])
            ).status_code == 404
            now += 2
            for invalid in ("invalid", token):
                response = await client.post("/api/proposals", json={**data, "form_token": invalid})
                assert response.status_code == 400
                assert response.json()["code"] == "form_too_fast"
            assert not await cache.exists(antispam._rate_key(address))
            now += 1
            for _ in range(5):
                response = await client.post("/api/proposals", json=data)
                assert response.status_code == 201
            refused = await client.post("/api/proposals", json=data)
            assert refused.status_code == 429
            assert refused.json()["code"] == "rate_limited"
            assert 0 < int(refused.headers["Retry-After"]) <= 3600
            assert await database.scalar(select(func.count()).select_from(Proposal)) == 5
            assert (
                await database.scalar(
                    select(func.count()).select_from(AuditLog).where(AuditLog.entity == "proposal")
                )
                == 5
            )
    finally:
        await cache.delete(antispam._rate_key(address))
        await cache.aclose()


async def test_proposal_review_history_and_stale_decision(database, product, valid_form):
    _, _, actor = product
    service = ProposalService(database)
    token = await service.submit(
        ProposalCreate(type="idea", title="Example", body="Text", form_token=valid_form),
        f"test-{uuid.uuid4()}",
    )
    assert (await service.public_status(token.status_token)).status == "new"
    from app.api.schemas.proposals import ProposalQuery

    proposals = (await service.list_proposals(ProposalQuery())).items
    proposal = next(proposal for proposal in proposals if proposal.title == "Example")
    result = await service.decide(
        actor,
        proposal.id,
        ProposalDecision(expected_status="new", to_status="on_hold", comment="Later"),
    )
    assert result.reviews[0].admin_name == "test-admin"
    with pytest.raises(ApiError) as stale:
        await service.decide(
            actor, proposal.id, ProposalDecision(expected_status="new", to_status="approved")
        )
    assert stale.value.payload["code"] == "already_decided"
    assert (await service.public_status(token.status_token)).reviews[0].comment == "Later"
    assert "author_email" not in (await service.public_status(token.status_token)).model_dump()
    audit = await database.scalar(
        select(AuditLog).where(AuditLog.entity_id == str(proposal.id), AuditLog.action == "hold")
    )
    assert audit.entity_label == "Example"


async def test_backlog_search_with_five_thousand_tasks(database, product):
    repo, _, _ = product
    now = datetime.now(UTC)
    await database.execute(
        insert(Task),
        [
            {
                "id": uuid.uuid4(),
                "repo_id": repo.id,
                "organization_id": repo.organization_id,
                "github_id": f"mock-{number}",
                "number": number,
                "title": "Orbit integration issue",
                "state": "open",
                "created_at": now - timedelta(seconds=number),
                "updated_at": now,
            }
            for number in range(1, 5001)
        ],
    )
    await database.commit()
    start = time.perf_counter()
    found = await BacklogService(database).list_tasks(TaskQuery(q="integration", page=2))
    print(f"5,000 task search: {(time.perf_counter() - start) * 1000:.1f} ms")
    assert found.total == 5000 and len(found.items) == 50


async def test_webhook_signature_boundary(monkeypatch):
    from app.main import app

    jobs = []

    async def enqueue(*args, **kwargs):
        jobs.append((args, kwargs))

    monkeypatch.setattr(get_settings(), "github_webhook_secret", "test-secret")
    monkeypatch.setattr("app.api.routes.github_webhook.enqueue", enqueue)
    data = b'{"issue":{"number":1}}'
    signature = hmac.new(b"test-secret", data, hashlib.sha256).hexdigest()
    headers = {"X-GitHub-Event": "issues", "X-GitHub-Delivery": "delivery-1"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        rejected = await client.post("/api/webhooks/github", content=data, headers=headers)
        assert rejected.status_code == 401
        accepted = await client.post(
            "/api/webhooks/github",
            content=data,
            headers={
                **headers,
                "X-Hub-Signature-256": f"sha256={signature}",
            },
        )
        assert accepted.status_code == 202
    assert jobs == [
        (
            (
                "process_github_webhook",
                "delivery-1",
                "issues",
                GitHubWebhook({"issue": {"number": 1}}),
            ),
            {"job_id": "orbit:github:delivery:delivery-1"},
        )
    ]


async def test_task_approval_creates_one_issue(database, product, monkeypatch, valid_form):
    from app.api.schemas.proposals import ProposalQuery

    repo, _, actor = product
    count = 0
    real_client = httpx.AsyncClient

    def github(request):
        nonlocal count
        assert request.method == "POST"
        assert request.url.path == "/repos/orbit-test/example/issues"
        count += 1
        return httpx.Response(201, json=sample_issue())

    monkeypatch.setattr(
        "app.services.backlog.httpx.AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(github), **kw),
    )
    service = ProposalService(database)
    await service.submit(
        ProposalCreate(
            type="task",
            title="Add issue",
            body="Text",
            form_token=valid_form,
        ),
        f"test-{uuid.uuid4()}",
    )
    proposal = (await service.list_proposals(ProposalQuery(type="task"))).items[0]
    decision = ProposalDecision(
        expected_status="new",
        to_status="approved",
        task=TaskCreate(repository_id=repo.id, title=proposal.title),
    )
    result = await service.decide(actor, proposal.id, decision)
    assert result.created_task_id is not None
    with pytest.raises(ApiError, match="Decided by someone"):
        await service.decide(actor, proposal.id, decision)
    await service.decide(
        actor,
        proposal.id,
        ProposalDecision(expected_status="approved", to_status="on_hold", comment="Check"),
    )
    again = await service.decide(
        actor,
        proposal.id,
        ProposalDecision(expected_status="on_hold", to_status="approved"),
    )
    assert again.created_task_id == result.created_task_id and count == 1
    assert [review.to_status for review in again.reviews] == ["approved", "on_hold", "approved"]


async def test_webhook_worker_ignores_duplicate_deliveries(database, product, monkeypatch):
    from contextlib import asynccontextmanager

    from app import worker
    from app.models import WebhookDelivery

    repo, _, _ = product
    await database.commit()
    real_client = httpx.AsyncClient
    requests = []

    def github(request):
        requests.append(request.url.path)
        return httpx.Response(200, json=sample_issue())

    @asynccontextmanager
    async def worker_transaction():
        try:
            yield database
            await database.commit()
        except BaseException:
            await database.rollback()
            raise

    async def token(self, installation_id, user_token=None):
        assert installation_id == repo.organization.installation_id
        return "mock-installation"

    monkeypatch.setattr(
        worker, "SessionLocal", type("Sessions", (), {"begin": staticmethod(worker_transaction)})
    )
    monkeypatch.setattr(worker.GitHub, "token", token)
    monkeypatch.setattr(
        worker.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(github), **kw),
    )
    job = GitHubWebhook(
        {
            "installation": {"id": repo.organization.installation_id},
            "repository": {"id": repo.github_id},
            "issue": {"number": 1},
        }
    )
    await worker.process_github_webhook({}, "delivery-test", "issues", job)
    await worker.process_github_webhook({}, "delivery-test", "issues", job)
    assert requests == ["/repos/orbit-test/example/issues/1"]
    assert await database.get(WebhookDelivery, "delivery-test") is not None
    assert (await BacklogService(database).list_tasks(TaskQuery())).total == 1


async def test_full_import_then_incremental_sync(database, product):
    from app.integrations.github import GitHub
    from app.services.github_sync import sync_organization

    repo, project, _ = product
    org = repo.organization
    issue_queries = []
    issue = sample_issue()
    issue["assignees"] = [{"login": "ana"}]

    def connection(*nodes):
        return {"nodes": list(nodes), "pageInfo": {"hasNextPage": False}}

    def github(request):
        path = request.url.path
        if path == "/orgs/orbit-test/members":
            return httpx.Response(200, json=[{"id": 11, "login": "ana", "avatar_url": None}])
        if path == "/installation/repositories":
            return httpx.Response(
                200, json={"repositories": [{"id": repo.github_id, "name": repo.name}]}
            )
        if path.endswith(("/labels", "/milestones")):
            return httpx.Response(200, json=[])
        if path.endswith("/issues"):
            issue_queries.append(dict(request.url.params))
            return httpx.Response(200, json=[issue])
        assert path == "/graphql"
        query = json.loads(request.content)["query"]
        if "projectsV2(" in query:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "organization": {
                            "projectsV2": connection(
                                {"id": project.github_id, "title": project.title}
                            ),
                        }
                    }
                },
            )
        if " fields(" in query:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "node": {
                            "fields": connection(
                                {
                                    "id": "status",
                                    "name": "Status",
                                    "dataType": "SINGLE_SELECT",
                                    "options": [{"id": "todo", "name": "Todo"}],
                                }
                            )
                        }
                    }
                },
            )
        if " items(" in query:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "node": {
                            "items": connection(
                                {
                                    "id": "PVTI_1",
                                    "isArchived": False,
                                    "project": {"id": project.github_id},
                                    "content": {"id": issue["node_id"], "__typename": "Issue"},
                                    "fieldValues": connection(
                                        {"optionId": "todo", "field": {"id": "status"}}
                                    ),
                                }
                            )
                        }
                    }
                },
            )
        raise AssertionError(query)

    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as http:
        await sync_organization(
            GitHub(http), database, org, "test-installation", commit_sources=True
        )
        await database.commit()
        first = (await BacklogService(database).list_tasks(TaskQuery())).items[0]
        assert first.assignees[0].github_login == "ana" and first.status == "Todo"
        issue.update(title="Reconciled", updated_at="2026-12-22T13:00:00Z")
        await sync_organization(
            GitHub(http), database, org, "test-installation", commit_sources=True
        )
        await database.commit()
        second = (await BacklogService(database).list_tasks(TaskQuery())).items[0]
        assert second.id == first.id and second.title == "Reconciled"
    assert "since" not in issue_queries[0] and "since" in issue_queries[1]


async def test_background_rate_limit_defers_further_calls():
    from app.integrations.github import GitHub, RateLimited

    requests = []

    def github(request):
        requests.append(request.url.path)
        return httpx.Response(
            200,
            json={},
            headers={
                "X-RateLimit-Remaining": "1",
                "X-RateLimit-Reset": str(int(time.time()) + 60),
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as http:
        github_client = GitHub(http, background=True)
        await github_client.request("GET", "/first", "test-token")
        with pytest.raises(RateLimited) as limited:
            await github_client.request("GET", "/next", "test-token")
        assert limited.value.delay > 0
    assert requests == ["/first"]


class GitHubEmulator:
    """One issue on GitHub. As on the real one, a comment moves its `updated_at`."""

    def __init__(self) -> None:
        self.issue = sample_issue() | {"comments": 0}
        self.clock = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

    def _touch(self) -> None:
        self.clock += timedelta(seconds=5)
        self.issue["updated_at"] = self.clock.strftime("%Y-%m-%dT%H:%M:%SZ")

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/access_tokens"):
            return httpx.Response(201, json={"token": "app-token"})
        if path.endswith("/comments"):
            self._touch()
            self.issue["comments"] += 1
            comment = {
                "id": self.issue["comments"],
                "body": json.loads(request.content)["body"],
                "user": {"login": "orbit"},
                "created_at": self.issue["updated_at"],
            }
            return httpx.Response(201, json=comment)
        if request.method == "PATCH":
            self._touch()
            changes = json.loads(request.content)
            if "labels" in changes:
                changes["labels"] = [
                    label for label in REPOSITORY_LABELS if label["name"] in changes["labels"]
                ]
            self.issue |= changes
        return httpx.Response(200, json=self.issue)


REPOSITORY_LABELS = [
    {"id": 1, "name": "bug", "color": "ff0000"},
    {"id": 2, "name": "backend", "color": "00ff00"},
]


@pytest.fixture
def github(monkeypatch):
    emulator = GitHubEmulator()
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        "app.services.backlog.httpx.AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(emulator), **kw),
    )
    monkeypatch.setattr("app.integrations.github.GitHub.app_jwt", staticmethod(lambda: "jwt"))
    return emulator


@pytest.mark.parametrize("github_token", ["test-user-token", None])
async def test_own_comments_do_not_look_like_a_conflict(database, product, github, github_token):
    repo, _, admin = product
    actor = replace(admin, github_token=github_token)
    backlog = BacklogService(database)
    task = await store_issue(database, repo, github.issue)
    await database.commit()

    await backlog.add_comment(actor, task.id, CommentCreate(body="On it"))
    for title in ("First edit", "Second edit"):
        current = await backlog.get_task(task.id)
        updated = await backlog.update_task(
            actor, task.id, TaskUpdate(expected_updated_at=current.updated_at, title=title)
        )
        assert updated.title == title
    assert updated.comments_count == github.issue["comments"]


async def test_history_is_readable(database, product, github):
    repo, project, actor = product
    repo.labels = REPOSITORY_LABELS
    backlog = BacklogService(database)
    task = await store_issue(database, repo, github.issue)
    await database.commit()
    await backlog.update_task(
        actor,
        task.id,
        TaskUpdate(
            expected_updated_at=task.updated_at,
            label_ids=[github_uuid("label", label["id"]) for label in REPOSITORY_LABELS],
        ),
    )
    assert named_values(project, {"status": "done", "gone": 3}) == {"Status": "Done", "gone": 3}
    labels = next(event for event in await backlog.history(task.id) if event.field == "labels")
    assert (labels.before, labels.after) == (None, "bug, backend")
