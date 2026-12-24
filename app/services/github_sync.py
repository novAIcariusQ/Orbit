"""Reconcile local GitHub mirrors from authoritative API responses."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.common import name_key
from app.integrations.github import (
    FIELDS,
    ITEM_BY_ID,
    ITEMS,
    PROJECTS,
    GitHub,
    field_text,
    item_values,
    project_value,
    repository_path,
    status_field,
)
from app.models import Org, Person, Project, ProjectItem, Repo, Task, TaskAssignment, User
from app.services.product import audit

ASSIGNEE_PREFIX = "assignee:"
GITHUB_NAMESPACE = uuid.UUID("c88c7a92-fb1d-4987-aaa0-2a56d13fdc54")
PROJECT_FIELD_TYPES = {
    "SINGLE_SELECT": "single_select",
    "ITERATION": "iteration",
    "DATE": "date",
    "NUMBER": "number",
    "TEXT": "text",
}


def github_uuid(kind: str, github_id: int) -> uuid.UUID:
    return uuid.uuid5(GITHUB_NAMESPACE, f"{kind}:{github_id}")


def github_time(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(microsecond=0)


def label_data(raw: dict) -> dict:
    return {
        "id": str(github_uuid("label", raw["id"])),
        "name": raw["name"],
        "color": raw.get("color"),
    }


def milestone_data(raw: dict) -> dict:
    return {"id": str(github_uuid("milestone", raw["id"])), "title": raw["title"]}


async def replace_assignments(session: AsyncSession, task: Task, labels: list[str]) -> None:
    logins = [login.casefold() for login in task.github_assignees]
    slugs = [name[len(ASSIGNEE_PREFIX) :] for name in labels if name.startswith(ASSIGNEE_PREFIX)]
    people = await session.scalars(
        select(Person).where(
            func.lower(Person.github_login).in_(logins) | Person.assignment_slug.in_(slugs),
        ),
    )
    await session.execute(delete(TaskAssignment).where(TaskAssignment.task_id == task.id))
    session.add_all(
        TaskAssignment(
            task_id=task.id,
            person_id=person.id,
            source="github" if (person.github_login or "").casefold() in logins else "platform",
        )
        for person in people
    )


def issue_snapshot(task: Task) -> dict:
    return {
        "title": task.title,
        "body": task.body,
        "state": task.state,
        "labels": [label["name"] for label in task.labels],
        "assignees": task.github_assignees,
        "milestone": task.milestone["title"] if task.milestone else None,
    }


async def store_issue(
    session: AsyncSession,
    repo: Repo,
    raw: dict,
    *,
    imported: bool = True,
) -> Task:
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(raw["node_id"], 0))),
    )
    task = await session.scalar(
        select(Task).where(Task.github_id == raw["node_id"]).with_for_update(of=Task),
    )
    updated_at = github_time(raw["updated_at"])
    if task is not None and task.updated_at > updated_at:
        return task
    before = issue_snapshot(task) if task is not None else None
    if task is None:
        task = Task(
            github_id=raw["node_id"],
            kind="issue",
            created_at=github_time(raw["created_at"]),
        )
        session.add(task)
    task.organization = repo.organization
    task.repository = repo
    task.number = raw["number"]
    task.title = raw["title"]
    task.body = raw.get("body") or ""
    task.state = raw["state"]
    task.author = (raw.get("user") or {}).get("login")
    task.github_url = raw.get("html_url")
    task.comments_count = raw.get("comments", 0)
    labels = raw.get("labels", [])
    task.labels = [
        label_data(label) for label in labels if not label["name"].startswith(ASSIGNEE_PREFIX)
    ]
    task.label_keys = [name_key(label["name"]) for label in task.labels]
    milestone = raw.get("milestone")
    task.milestone = milestone_data(milestone) if milestone else None
    task.milestone_key = name_key(milestone["title"]) if milestone else None
    task.github_assignees = [assignee["login"] for assignee in raw.get("assignees", [])]
    task.raw_json = raw
    task.updated_at = updated_at
    await session.flush()
    await replace_assignments(session, task, [label["name"] for label in labels])
    if imported and before != issue_snapshot(task):
        await audit(
            session,
            None,
            "task",
            task,
            task.title,
            "create" if before is None else "update",
            before=before,
            after=issue_snapshot(task),
        )
    return task


async def sync_repo(client: GitHub, session: AsyncSession, repo: Repo, token: str) -> None:
    path = repository_path(repo.organization.login, repo.name)
    started = datetime.now(UTC)
    repo.labels = [raw async for raw in client.pages(f"{path}/labels?per_page=100", token)]
    repo.milestones = [
        raw async for raw in client.pages(f"{path}/milestones?state=all&per_page=100", token)
    ]
    url = f"{path}/issues?state=all&sort=updated&direction=asc&per_page=100"
    if repo.last_synced_at:
        since = repo.last_synced_at - timedelta(seconds=2)
        url += f"&since={since.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    async for raw in client.pages(url, token):
        if "pull_request" not in raw:
            await store_issue(session, repo, raw)
    repo.last_synced_at = started


async def sync_members(client: GitHub, session: AsyncSession, org: Org, token: str) -> None:
    people = {
        person.github_id: person
        for person in await session.scalars(select(Person).where(Person.github_id.is_not(None)))
    }
    active = set()
    async for member in client.pages(f"/orgs/{org.login}/members?per_page=100", token):
        active.add(member["id"])
        person = people.get(member["id"])
        if person is None:
            person = Person(
                github_id=member["id"],
                github_login=member["login"],
                name=member.get("name") or member["login"],
                organizations=[org.github_id],
                avatar_url=member.get("avatar_url"),
            )
            session.add(person)
            await audit(session, None, "person", person, person.name, "create")
        else:
            person.github_login = member["login"]
            person.avatar_url = member.get("avatar_url")
            person.organizations = sorted(set(person.organizations) | {org.github_id})
        await session.execute(
            update(User)
            .where(
                func.lower(User.github_login) == member["login"].casefold(),
                User.person_id.is_(None),
            )
            .values(person_id=person.id),
        )
    for person in people.values():
        if person.github_id not in active and org.github_id in person.organizations:
            person.organizations = [
                value for value in person.organizations if value != org.github_id
            ]


async def sync_project(
    client: GitHub,
    session: AsyncSession,
    project: Project,
    token: str,
) -> None:
    fields = []
    async for raw in client.connection(FIELDS, token, ("node", "fields"), id=project.github_id):
        kind = PROJECT_FIELD_TYPES.get(raw.get("dataType"))
        if not kind:
            continue
        options = raw.get("options", [])
        if kind == "iteration":
            config = raw["configuration"]
            options = [
                {"id": item["id"], "name": item["title"]}
                for item in config["iterations"] + config["completedIterations"]
            ]
        fields.append({"id": raw["id"], "name": raw["name"], "type": kind, "options": options})
    project.fields = fields
    seen = set()
    async for raw in client.connection(ITEMS, token, ("node", "items"), id=project.github_id):
        if await sync_project_item(client, session, project, token, raw):
            seen.add(raw["id"])
    await session.execute(
        delete(ProjectItem).where(
            ProjectItem.project_id == project.id,
            ProjectItem.github_id.not_in(seen),
        ),
    )


def named_values(project: Project, values: dict) -> dict:
    fields = {field["id"]: field for field in project.fields}
    return {
        fields[key]["name"] if key in fields else key: field_text(fields.get(key), value)
        for key, value in values.items()
    }


async def sync_project_item(
    client: GitHub,
    session: AsyncSession,
    project: Project,
    token: str,
    raw: dict,
) -> bool:
    content = raw.get("content") or {}
    kind = content.get("__typename")
    if raw.get("isArchived") or kind not in {"Issue", "DraftIssue"}:
        return False
    task = await session.scalar(select(Task).where(Task.github_id == content["id"]))
    if kind == "DraftIssue":
        await session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(content["id"], 0))),
        )
        task = await session.scalar(
            select(Task)
            .where(Task.github_id == content["id"])
            .execution_options(populate_existing=True),
        )
        updated_at = github_time(content["updatedAt"])
        if task is None or task.updated_at <= updated_at:
            before = issue_snapshot(task) if task is not None else None
            if task is None:
                task = Task(
                    github_id=content["id"],
                    kind="draft",
                    state="open",
                    labels=[],
                    github_assignees=[],
                )
                session.add(task)
            task.organization = project.organization
            task.title = content["title"]
            task.body = content.get("body") or ""
            task.author = (content.get("creator") or {}).get("login")
            task.created_at = github_time(content["createdAt"])
            task.updated_at = updated_at
            await session.flush()
            after = issue_snapshot(task)
            if before != after:
                await audit(
                    session,
                    None,
                    "task",
                    task,
                    task.title,
                    "create" if before is None else "update",
                    before=before,
                    after=after,
                )
    if task is None:
        repo = await session.scalar(
            select(Repo).where(Repo.github_id == content["repository"]["databaseId"]),
        )
        if repo is None or repo.is_excluded or not repo.is_available:
            return False
        path = repository_path(repo.organization.login, repo.name)
        repo_token = token
        if repo.organization_id != project.organization_id:
            repo_token = await client.token(repo.organization.installation_id)
        response = await client.request(
            "GET", f"{path}/issues/{int(content['number'])}", repo_token
        )
        task = await store_issue(session, repo, response.json())
    connection = raw["fieldValues"]
    if connection["pageInfo"]["hasNextPage"]:
        values = await item_values(client, token, raw["id"])
    else:
        values = {
            key: value
            for field in connection["nodes"]
            if field
            for key, value in [project_value(field)]
            if key is not None
        }
    previous = await session.scalar(
        select(ProjectItem).where(ProjectItem.github_id == raw["id"]),
    )
    before = previous.values if previous else {}
    await store_item(session, project, task, raw["id"], values)
    if before != values:
        after_fields = named_values(project, values)
        before_fields = named_values(project, before)
        await audit(
            session,
            None,
            "task",
            task,
            task.title,
            "project_field",
            before=before_fields,
            after=after_fields,
        )
    return True


async def refresh_project_item(
    client: GitHub,
    session: AsyncSession,
    token: str,
    item_id: str,
    org_id: uuid.UUID,
) -> None:
    raw = (await client.graphql(ITEM_BY_ID, token, id=item_id))["node"]
    if raw:
        project = await session.scalar(
            select(Project).where(
                Project.github_id == raw["project"]["id"], Project.organization_id == org_id
            ),
        )
        if project is None:
            project = Project(
                github_id=raw["project"]["id"],
                title=raw["project"]["title"],
                organization_id=org_id,
            )
            session.add(project)
            await session.flush()
            await session.refresh(project, ["organization"])
            await sync_project(client, session, project, token)
            return
        if project.is_excluded or not project.is_available:
            return
        if await sync_project_item(client, session, project, token, raw):
            return
    await session.execute(delete(ProjectItem).where(ProjectItem.github_id == item_id))


async def store_item(
    session: AsyncSession,
    project: Project,
    task: Task,
    remote_id: str,
    values: dict,
) -> ProjectItem:
    status = status_field(project.fields)
    option_id = values.get(status["id"]) if status else None
    option_name = (
        next(
            (option["name"] for option in status["options"] if option["id"] == option_id),
            None,
        )
        if status
        else None
    )
    data = {
        "project_id": project.id,
        "task_id": task.id,
        "values": values,
        "status_key": name_key(option_name) if option_name is not None else None,
    }
    stmt = insert(ProjectItem).values(github_id=remote_id, **data)
    result = await session.scalars(
        stmt.on_conflict_do_update(index_elements=[ProjectItem.github_id], set_=data)
        .returning(ProjectItem)
        .execution_options(populate_existing=True),
    )
    item = result.one()
    item.project = project
    return item


async def sync_organization(
    client: GitHub,
    session: AsyncSession,
    org: Org,
    token: str,
    *,
    commit_sources: bool = False,
) -> None:
    await sync_members(client, session, org, token)
    if commit_sources:
        await session.commit()
    repos = {
        repo.github_id: repo
        for repo in await session.scalars(select(Repo).where(Repo.organization_id == org.id))
    }
    missing_repos = set(repos)
    async for remote in client.pages(
        "/installation/repositories?per_page=100",
        token,
        "repositories",
    ):
        missing_repos.discard(remote["id"])
        repo = repos.get(remote["id"])
        if repo is None:
            repo = Repo(github_id=remote["id"], organization=org)
            session.add(repo)
        repo.name = remote["name"]
        repo.is_available = True
        await session.flush()
        if not repo.is_excluded:
            await sync_repo(client, session, repo, token)
        if commit_sources:
            await session.commit()
    for remote_id in missing_repos:
        repos[remote_id].is_available = False
    projects = {
        project.github_id: project
        for project in await session.scalars(
            select(Project).where(Project.organization_id == org.id)
        )
    }
    missing_projects = set(projects)
    async for remote in client.connection(
        PROJECTS, token, ("organization", "projectsV2"), login=org.login
    ):
        missing_projects.discard(remote["id"])
        project = projects.get(remote["id"])
        if project is None:
            project = Project(github_id=remote["id"], organization=org)
            session.add(project)
        project.title = remote["title"]
        project.is_available = True
        await session.flush()
        if not project.is_excluded:
            await sync_project(client, session, project, token)
        if commit_sources:
            await session.commit()
    for remote_id in missing_projects:
        projects[remote_id].is_available = False
    org.last_synced_at = datetime.now(UTC)
