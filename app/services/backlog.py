"""Backlog queries backed by the local mirror and GitHub-first writes."""

from __future__ import annotations

import math
import uuid
from contextlib import suppress
from datetime import date

import httpx
from sqlalchemy import func, or_, select, text

from app.api.errors import ApiError, conflict, not_found
from app.api.schemas.backlog import (
    BacklogFilters,
    Board,
    BoardCard,
    BoardColumn,
    ColumnQuery,
    Comment,
    CommentCreate,
    ProjectItemUpdate,
    RepositoryOptions,
    TaskCreate,
    TaskDetail,
    TaskEvent,
    TaskQuery,
    TaskSummary,
    TaskUpdate,
)
from app.api.schemas.backlog import (
    ProjectItem as ItemView,
)
from app.api.schemas.common import NamedOption, Page, name_key
from app.integrations.github import (
    GitHub,
    field_text,
    item_values,
    repository_path,
    status_field,
)
from app.models import (
    AuditLog,
    GitHubSyncError,
    Org,
    Person,
    Project,
    ProjectItem,
    Repo,
    Task,
    User,
)
from app.models.product import TaskAssignment
from app.services.auth import CurrentUser
from app.services.base import Service
from app.services.github_sync import (
    ASSIGNEE_PREFIX,
    github_time,
    github_uuid,
    issue_snapshot,
    label_data,
    milestone_data,
    store_issue,
    store_item,
)
from app.services.product import (
    actor_name,
    audit,
    page_rows,
    project_item,
    result_page,
    row,
    task_detail,
    task_summary,
    task_values,
    visible_project,
    visible_tasks,
)


def _event_text(value) -> str | None:
    if isinstance(value, list):
        return ", ".join(value) or None
    return None if value is None else str(value)


def available_repo():
    return Repo.is_available.is_(True) & Repo.is_excluded.is_(False)


def options(names) -> list[NamedOption]:
    return sorted(
        {name_key(name): NamedOption(key=name_key(name), name=name) for name in names}.values(),
        key=lambda item: item.name.casefold(),
    )


def issue_path(task: Task) -> str:
    if task.repository is None:
        raise ApiError(409, "draft_not_supported", "A project draft has no GitHub Issue")
    return f"{repository_path(task.organization.login, task.repository.name)}/issues/{task.number}"


def comment_view(raw: dict) -> Comment:
    return Comment(
        id=github_uuid("comment", raw["id"]),
        author=(raw.get("user") or {}).get("login", "GitHub"),
        avatar_url=(raw.get("user") or {}).get("avatar_url"),
        body=raw.get("body") or "",
        created_at=github_time(raw["created_at"]),
    )


class BacklogService(Service):
    async def filters(self) -> BacklogFilters:
        repos = list(
            await self.session.scalars(select(Repo).where(available_repo()).order_by(Repo.name))
        )
        projects = list(
            await self.session.scalars(
                select(Project).where(visible_project()).order_by(Project.title)
            )
        )
        organizations = list(await self.session.scalars(select(Org).order_by(Org.login)))
        return BacklogFilters(
            organizations=organizations,
            repositories=repos,
            projects=projects,
            statuses=options(
                option["name"]
                for project in projects
                for option in (status_field(project.fields) or {}).get("options", [])
            ),
            labels=options(
                label["name"]
                for repo in repos
                for label in repo.labels
                if not label["name"].startswith(ASSIGNEE_PREFIX)
            ),
            milestones=options(
                milestone["title"] for repo in repos for milestone in repo.milestones
            ),
        )

    async def repository_options(self, repository_id: uuid.UUID) -> RepositoryOptions:
        repo = await self._repo(repository_id)
        return RepositoryOptions(
            labels=[
                label_data(label)
                for label in repo.labels
                if not label["name"].startswith(ASSIGNEE_PREFIX)
            ],
            milestones=[milestone_data(milestone) for milestone in repo.milestones],
        )

    async def _repo(self, repository_id: uuid.UUID) -> Repo:
        repo = await self.session.scalar(
            select(Repo).where(Repo.id == repository_id, available_repo())
        )
        if repo is None:
            raise not_found("Repository")
        return repo

    async def _task(self, task_id: uuid.UUID) -> Task:
        task = await self.session.scalar(
            visible_tasks().where(Task.id == task_id).execution_options(populate_existing=True),
        )
        if task is None:
            raise not_found("Task")
        return task

    async def _project(self, project_id: uuid.UUID) -> Project:
        project = await self.session.scalar(
            select(Project).where(Project.id == project_id, visible_project()),
        )
        if project is None:
            raise not_found("Project")
        return project

    async def list_tasks(self, query: TaskQuery) -> Page[TaskSummary]:
        statement = visible_tasks()
        if query.state != "all":
            statement = statement.where(Task.state == query.state)
        for column, values in (
            (Task.organization_id, query.org),
            (Task.repo_id, query.repo),
            (Task.milestone_key, query.milestone),
        ):
            if values:
                statement = statement.where(column.in_(values))
        if query.label:
            statement = statement.where(Task.label_keys.contains(list(set(query.label))))
        if query.assignee:
            statement = statement.where(
                select(TaskAssignment.task_id)
                .where(
                    TaskAssignment.task_id == Task.id,
                    TaskAssignment.person_id.in_(query.assignee),
                )
                .exists(),
            )
        if query.project or query.status:
            item_filter = ProjectItem.project.has(visible_project())
            if query.project:
                item_filter &= ProjectItem.project_id.in_(query.project)
            if query.status:
                item_filter &= ProjectItem.status_key.in_(query.status)
            statement = statement.where(Task.project_items.any(item_filter))
        if query.q:
            statement = statement.where(
                or_(
                    Task.search_vector.op("@@")(
                        func.websearch_to_tsquery(text("'simple'"), query.q)
                    ),
                    Task.number == int(query.q.lstrip("#"))
                    if query.q.lstrip("#").isascii()
                    and query.q.lstrip("#").isdigit()
                    and len(query.q.lstrip("#")) < 10
                    else False,
                )
            )
        sort = {
            "updated": Task.updated_at,
            "created": Task.created_at,
            "title": func.lower(Task.title),
            "number": Task.number,
        }[query.sort]
        order = sort.asc() if query.order == "asc" else sort.desc()
        records, total = await page_rows(
            self.session,
            statement.order_by(order.nulls_last(), Task.id),
            query,
        )
        return result_page([task_summary(record) for record in records], total, query)

    async def get_task(self, task_id: uuid.UUID) -> TaskDetail:
        return task_detail(await self._task(task_id))

    async def _issue_fields(self, client, token, repo, data, remote: dict | None = None) -> dict:
        requested = data.model_fields_set
        creating = remote is None
        result = {}
        if creating or "label_ids" in requested or "assignee_ids" in requested:
            repo_path = repository_path(repo.organization.login, repo.name)
            raw = remote or {}
            given_labels = data.label_ids or []
            labels_by_id = {
                github_uuid("label", label["id"]): label["name"] for label in repo.labels
            }
            if creating or "label_ids" in requested:
                if set(given_labels) - labels_by_id.keys():
                    raise not_found("Label")
                result["labels"] = [
                    labels_by_id[label_id] for label_id in dict.fromkeys(given_labels)
                ]
            else:
                result["labels"] = [
                    label["name"]
                    for label in raw.get("labels", [])
                    if not label["name"].startswith(ASSIGNEE_PREFIX)
                ]
            if creating or "assignee_ids" in requested:
                ids = set(data.assignee_ids or [])
                people = list(await self.session.scalars(select(Person).where(Person.id.in_(ids))))
                if len(people) != len(ids):
                    raise not_found("Person")
                result["assignees"] = [
                    person.github_login for person in people if person.github_login
                ]
                existing = {label["name"] for label in repo.labels}
                for person in people:
                    if person.github_login:
                        continue
                    label = ASSIGNEE_PREFIX + person.assignment_slug
                    if label not in existing:
                        try:
                            await client.request(
                                "POST",
                                f"{repo_path}/labels",
                                token,
                                json={"name": label, "color": "ededed"},
                            )
                        except ApiError:
                            await client.request(
                                "GET",
                                f"{repo_path}/labels/{label}",
                                token,
                            )
                    result["labels"].append(label)
            else:
                result["labels"] += [
                    label["name"]
                    for label in raw.get("labels", [])
                    if label["name"].startswith(ASSIGNEE_PREFIX)
                ]
        if creating or "milestone_id" in requested:
            choices = {
                github_uuid("milestone", value["id"]): value["number"] for value in repo.milestones
            }
            if data.milestone_id is not None and data.milestone_id not in choices:
                raise not_found("Milestone")
            result["milestone"] = choices.get(data.milestone_id)
        return result

    async def _attributed(self, user: CurrentUser, body: str) -> str:
        if user.github_token:
            return body
        attribution = f"via platform by {await actor_name(self.session, user)}"
        main, separator, last = body.rpartition("\n\n")
        if separator and last.startswith("via platform by "):
            body = main
        elif body.startswith("via platform by ") and "\n" not in body:
            body = ""
        return f"{body}\n\n{attribution}".strip()

    async def _attribute_change(
        self,
        client: GitHub,
        user: CurrentUser,
        task: Task,
        description: str,
    ) -> None:
        if user.github_token or task.kind == "draft":
            return
        try:
            token = await client.token(task.organization.installation_id)
            await client.request(
                "POST",
                f"{issue_path(task)}/comments",
                token,
                json={"body": await self._attributed(user, description)},
            )
        except ApiError as error:
            self.session.add(
                GitHubSyncError(
                    source=task.repository.name,
                    message=f"Issue #{task.number} updated; attribution failed: {error}",
                )
            )
            return
        await self._refresh_issue(client, token, task)

    async def create_task(self, user: CurrentUser, data: TaskCreate) -> TaskDetail:
        return await self._create_issue(user, data, commit=True)

    async def _create_issue(
        self, user: CurrentUser, data: TaskCreate, *, commit: bool
    ) -> TaskDetail:
        repo = await self._repo(data.repository_id)
        project = await self._project(data.project_id) if data.project_id else None
        if project and project.organization_id != repo.organization_id:
            raise ApiError(
                422, "validation_error", "Choose a project from the repository organisation"
            )
        async with httpx.AsyncClient(timeout=15) as http:
            client = GitHub(http)
            token = await client.token(repo.organization.installation_id, user.github_token)
            fields = await self._issue_fields(client, token, repo, data)
            response = await client.request(
                "POST",
                f"{repository_path(repo.organization.login, repo.name)}/issues",
                token,
                json={
                    "title": data.title,
                    "body": await self._attributed(user, data.body),
                    **fields,
                },
            )
            task = await store_issue(self.session, repo, response.json(), imported=False)
            await audit(
                self.session, user, "task", task, task.title, "create", after=issue_snapshot(task)
            )
            if project:
                try:
                    await self._add_item(client, token, user, project, task, attribute=False)
                except ApiError as error:
                    self.session.add(
                        GitHubSyncError(
                            source=project.title,
                            message=f"Issue #{task.number} created; project add failed: {error}",
                        )
                    )
        task = await self._task(task.id)
        output = task_detail(task)
        if commit:
            await self.session.commit()
        return output

    async def update_task(
        self, user: CurrentUser, task_id: uuid.UUID, data: TaskUpdate
    ) -> TaskDetail:
        task = await self._task(task_id)
        if data.expected_updated_at.tzinfo is None:
            raise ApiError(422, "validation_error", "expected_updated_at must have a timezone")
        await self.session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(task.github_id, 0))),
        )
        async with httpx.AsyncClient(timeout=15) as http:
            client = GitHub(http)
            token = await client.token(task.organization.installation_id, user.github_token)
            if task.kind == "draft":
                await self._update_draft(client, token, user, task, data)
            else:
                await self._update_issue(client, token, user, task, data)
        output = await self.get_task(task.id)
        await self.session.commit()
        return output

    async def _update_issue(self, client, token, user, task, data) -> None:
        path = issue_path(task)
        remote = (await client.request("GET", path, token)).json()
        repo = task.repository
        if github_time(remote["updated_at"]) != data.expected_updated_at.replace(microsecond=0):
            await store_issue(self.session, repo, remote)
            current = await self.get_task(task.id)
            await self.session.commit()
            raise conflict(current)
        before = issue_snapshot(task)
        fields = await self._issue_fields(client, token, repo, data, remote)
        fields.update(
            {
                key: getattr(data, key)
                for key in ("title", "state")
                if getattr(data, key) is not None
            },
        )
        if "body" in data.model_fields_set:
            fields["body"] = await self._attributed(user, data.body or "")
        if fields:
            response = await client.request("PATCH", path, token, json=fields)
            task = await store_issue(self.session, repo, response.json(), imported=False)
            await audit(
                self.session,
                user,
                "task",
                task,
                task.title,
                "update",
                before=before,
                after=issue_snapshot(task),
            )
            if "body" not in fields:
                await self._attribute_change(client, user, task, "Updated in Orbit.")

    async def _update_draft(self, client, token, user, task, data) -> None:
        fields = data.model_fields_set - {"expected_updated_at"}
        if fields - {"title", "body"}:
            raise ApiError(
                409, "draft_not_supported", "Only title and body are editable on a draft"
            )
        selection = "id title body updatedAt"
        node = (
            await client.graphql(
                "query($id:ID!) { node(id:$id) { ... on DraftIssue { " + selection + " } } }",
                token,
                id=task.github_id,
            )
        )["node"]
        if not node:
            raise not_found("Draft")
        task.title, task.body = node["title"], node.get("body") or ""
        task.updated_at = github_time(node["updatedAt"])
        if task.updated_at != data.expected_updated_at.replace(microsecond=0):
            current = task_detail(task)
            await self.session.commit()
            raise conflict(current)
        if not fields:
            return
        before = issue_snapshot(task)
        values = {"draftIssueId": task.github_id}
        if data.title is not None:
            values["title"] = data.title
        if "body" in fields:
            values["body"] = await self._attributed(user, data.body or "")
        elif not user.github_token:
            values["body"] = await self._attributed(user, task.body)
        result = await client.graphql(
            "mutation($input:UpdateProjectV2DraftIssueInput!) {"
            " updateProjectV2DraftIssue(input:$input) { draftIssue { " + selection + " } } }",
            token,
            input=values,
        )
        node = result["updateProjectV2DraftIssue"]["draftIssue"]
        task.title, task.body = node["title"], node.get("body") or ""
        task.updated_at = github_time(node["updatedAt"])
        await audit(
            self.session,
            user,
            "task",
            task,
            task.title,
            "update",
            before=before,
            after=issue_snapshot(task),
        )

    async def list_comments(self, task_id: uuid.UUID) -> list[Comment]:
        task = await self._task(task_id)
        if task.kind == "draft":
            return []
        async with httpx.AsyncClient(timeout=15) as http:
            client = GitHub(http)
            token = await client.token(task.organization.installation_id)
            return [
                comment_view(raw)
                async for raw in client.pages(
                    f"{issue_path(task)}/comments?per_page=100",
                    token,
                )
            ]

    async def add_comment(
        self, user: CurrentUser, task_id: uuid.UUID, data: CommentCreate
    ) -> Comment:
        task = await self._task(task_id)
        async with httpx.AsyncClient(timeout=15) as http:
            client = GitHub(http)
            token = await client.token(task.organization.installation_id, user.github_token)
            result = await client.request(
                "POST",
                f"{issue_path(task)}/comments",
                token,
                json={"body": await self._attributed(user, data.body)},
            )
            comment = comment_view(result.json())
            await self._refresh_issue(client, token, task)
        await audit(
            self.session, user, "task", task, task.title, "comment", after={"comment": comment.body}
        )
        await self.session.commit()
        return comment

    async def _refresh_issue(self, client: GitHub, token: str, task: Task) -> None:
        """Take over the issue after a comment: GitHub moves its `updated_at`.

        With the old time the next edit of the task would look like a conflict. The
        comment is already published, so a failed read is left to the webhook.
        """
        with suppress(ApiError):
            response = await client.request("GET", issue_path(task), token)
            await store_issue(self.session, task.repository, response.json())

    async def history(self, task_id: uuid.UUID) -> list[TaskEvent]:
        task = await self._task(task_id)
        entries = await self.session.execute(
            select(AuditLog, User.login, User.github_login, User.email)
            .outerjoin(User, User.id == AuditLog.actor_id)
            .where(AuditLog.entity == "task", AuditLog.entity_id == str(task.id))
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()),
        )
        output = []
        for entry, login, github_login, email in entries:
            before, after = entry.before or {}, entry.after or {}
            for field in sorted(before.keys() | after.keys()):
                if before.get(field) != after.get(field):
                    output.append(
                        TaskEvent(
                            id=f"{entry.id}:{field}",
                            actor=login or github_login or email,
                            field=field,
                            before=_event_text(before.get(field)),
                            after=_event_text(after.get(field)),
                            created_at=entry.created_at,
                        )
                    )
        return output

    async def _add_item(self, client, token, user, project, task, *, attribute=True) -> ProjectItem:
        data = await client.graphql(
            "mutation($input:AddProjectV2ItemByIdInput!) {"
            " addProjectV2ItemById(input:$input) { item { id } } }",
            token,
            input={"projectId": project.github_id, "contentId": task.github_id},
        )
        remote_id = data["addProjectV2ItemById"]["item"]["id"]
        existing = await self.session.scalar(
            select(ProjectItem).where(ProjectItem.github_id == remote_id)
        )
        if existing:
            return existing
        item = await store_item(self.session, project, task, remote_id, {})
        if attribute:
            await self._attribute_change(
                client,
                user,
                task,
                f"Added to project {project.title}.",
            )
        await audit(
            self.session,
            user,
            "task",
            task,
            task.title,
            "add_to_project",
            after={"project": project.title},
        )
        return item

    async def add_to_project(
        self, user: CurrentUser, task_id: uuid.UUID, project_id: uuid.UUID
    ) -> ItemView:
        task = await self._task(task_id)
        project = await self._project(project_id)
        if task.kind == "draft" or project.organization_id != task.organization_id:
            raise ApiError(
                422, "validation_error", "Choose an issue and a project from one organisation"
            )
        async with httpx.AsyncClient(timeout=15) as http:
            client = GitHub(http)
            token = await client.token(project.organization.installation_id, user.github_token)
            item = await self._add_item(client, token, user, project, task)
        output = project_item(item)
        await self.session.commit()
        return output

    async def update_project_item(
        self, user: CurrentUser, item_id: uuid.UUID, data: ProjectItemUpdate
    ) -> ItemView:
        item = await row(self.session, ProjectItem, item_id)
        project = await self._project(item.project_id)
        task = await self._task(item.task_id)
        field = next((field for field in project.fields if field["id"] == data.field_id), None)
        if field is None:
            raise not_found("Field")
        value = self._field_input(field, data.value)
        async with httpx.AsyncClient(timeout=15) as http:
            client = GitHub(http)
            token = await client.token(project.organization.installation_id, user.github_token)
            values = await item_values(client, token, item.github_id)
            old = values.get(data.field_id)
            if old != data.expected_value and old != data.value:
                await store_item(self.session, project, task, item.github_id, values)
                current = await self.get_task(task.id)
                await self.session.commit()
                raise conflict(current)
            if old != data.value:
                params = {
                    "projectId": project.github_id,
                    "itemId": item.github_id,
                    "fieldId": data.field_id,
                }
                if value is None:
                    mutation, input_type = (
                        "clearProjectV2ItemFieldValue",
                        "ClearProjectV2ItemFieldValueInput",
                    )
                    values.pop(data.field_id, None)
                else:
                    mutation, input_type = (
                        "updateProjectV2ItemFieldValue",
                        "UpdateProjectV2ItemFieldValueInput",
                    )
                    params["value"] = value
                    values[data.field_id] = data.value
                await client.graphql(
                    f"mutation($input:{input_type}!) {{ "
                    f"{mutation}(input:$input) {{ projectV2Item {{ id }} }} }}",
                    token,
                    input=params,
                )
                await self._attribute_change(
                    client,
                    user,
                    task,
                    f"Updated {field['name']} in project {project.title}.",
                )
                await audit(
                    self.session,
                    user,
                    "task",
                    task,
                    task.title,
                    "project_field",
                    before={field["name"]: field_text(field, old)},
                    after={field["name"]: field_text(field, data.value)},
                )
            item = await store_item(self.session, project, task, item.github_id, values)
        output = project_item(item)
        await self.session.commit()
        return output

    @staticmethod
    def _field_input(field: dict, value):
        if value is None:
            return None
        kind = field["type"]
        keys = {
            "single_select": "singleSelectOptionId",
            "iteration": "iterationId",
            "number": "number",
            "text": "text",
            "date": "date",
        }
        valid = (
            (isinstance(value, int | float) and math.isfinite(value))
            if kind == "number"
            else isinstance(value, str)
        )
        if valid and kind in {"single_select", "iteration"}:
            valid = value in {option["id"] for option in field["options"]}
        if valid and kind == "date":
            try:
                valid = date.fromisoformat(value).isoformat() == value
            except ValueError:
                valid = False
        if not valid:
            raise ApiError(422, "validation_error", "Invalid project field value", field="value")
        return {keys[kind]: value}

    async def remove_project_item(self, user: CurrentUser, item_id: uuid.UUID) -> None:
        item = await row(self.session, ProjectItem, item_id)
        project = await self._project(item.project_id)
        task = await self._task(item.task_id)
        async with httpx.AsyncClient(timeout=15) as http:
            client = GitHub(http)
            token = await client.token(project.organization.installation_id, user.github_token)
            await client.graphql(
                "mutation($input:DeleteProjectV2ItemInput!) {"
                " deleteProjectV2Item(input:$input) { deletedItemId } }",
                token,
                input={"projectId": project.github_id, "itemId": item.github_id},
            )
            await self._attribute_change(
                client,
                user,
                task,
                f"Removed from project {project.title}.",
            )
        await self.session.delete(item)
        await audit(
            self.session,
            user,
            "task",
            task,
            task.title,
            "remove_from_project",
            before={"project": project.title},
        )
        await self.session.commit()

    async def board(self, project_id: uuid.UUID) -> Board:
        project = await self._project(project_id)
        field = status_field(project.fields)
        if field is None:
            raise not_found("Status field")
        columns = []
        for option in [{"id": None, "name": None}, *field["options"]]:
            cards = await self._board_column(project, field, ColumnQuery(option_id=option["id"]))
            if option["id"] is not None or cards.total:
                columns.append(
                    BoardColumn(option_id=option["id"], name=option["name"], cards=cards)
                )
        return Board(project=project, status_field_id=field["id"], columns=columns)

    async def board_column(self, project_id: uuid.UUID, query: ColumnQuery) -> Page[BoardCard]:
        project = await self._project(project_id)
        field = status_field(project.fields)
        if field is None:
            raise not_found("Status field")
        return await self._board_column(project, field, query)

    async def _board_column(self, project, field, query):
        statement = (
            visible_tasks()
            .join(ProjectItem, ProjectItem.task_id == Task.id)
            .where(
                ProjectItem.project_id == project.id,
            )
        )
        value = ProjectItem.values[field["id"]].astext
        if query.option_id is None:
            statement = statement.where(
                or_(
                    value.is_(None),
                    value.not_in(
                        [option["id"] for option in field["options"]],
                    ),
                )
            )
        else:
            statement = statement.where(value == query.option_id)
        records, total = await page_rows(
            self.session,
            statement.order_by(Task.updated_at.desc(), Task.id),
            query,
        )
        cards = []
        for task in records:
            item = next(item for item in task.project_items if item.project_id == project.id)
            cards.append(BoardCard(**task_values(task, item), item_id=item.id))
        return result_page(cards, total, query)
