"""Tasks, projects and the board in memory.

Titles starting with a marker behave specially, to try the error screens:
`[conflict]` answers the first save of the task and the first save of a project field
with 409, `[github-down]` every save with 502.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Iterable

from app.api.errors import ApiError, conflict, github_failed, not_found
from app.api.schemas.backlog import (
    BacklogFilters,
    Board,
    BoardCard,
    BoardColumn,
    ColumnQuery,
    Comment,
    CommentCreate,
    Label,
    OrganizationRef,
    ProjectField,
    ProjectItem,
    ProjectItemUpdate,
    RepositoryOptions,
    TaskCreate,
    TaskDetail,
    TaskEvent,
    TaskQuery,
    TaskSummary,
    TaskUpdate,
)
from app.api.schemas.common import NamedOption, Page, PersonRef, name_key
from app.services.auth import CurrentUser
from app.services.backlog import BacklogService
from devserver.store import Store, find, now, paginate

CONFLICT_MARK = "[conflict]"
FAILURE_MARK = "[github-down]"
ASSIGNEE_PREFIX = "assignee:"

# Three of each: one always differs both from the old value and from the new one.
VALUES_FROM_GITHUB = {
    "date": ("2027-01-11", "2027-01-12", "2027-01-13"),
    "number": (5.0, 8.0, 13.0),
    "text": ("Changed in GitHub", "Changed in GitHub again", "Changed in GitHub once more"),
}


def _options(names: Iterable[str]) -> list[NamedOption]:
    unique = {name_key(name): name for name in names if not name.startswith(ASSIGNEE_PREFIX)}
    return [NamedOption(key=key, name=name) for key, name in unique.items()]


def _slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


class DevBacklog(BacklogService):
    def __init__(self, store: Store) -> None:
        self.store = store
        # Ids of tasks and project items that have shown their conflict already.
        self.conflicted: set[uuid.UUID] = set()

    def _excluded(self) -> set[uuid.UUID]:
        return {
            source.id
            for organization in self.store.organizations.values()
            for source in (*organization.repositories, *organization.projects)
            if source.is_excluded
        }

    def _visible_tasks(self) -> list[TaskDetail]:
        excluded = self._excluded()
        return [
            task
            for task in self.store.tasks.values()
            if not (task.repository and task.repository.id in excluded)
        ]

    async def filters(self) -> BacklogFilters:
        store, excluded = self.store, self._excluded()
        repositories = [row for row in store.repositories.values() if row.id not in excluded]
        projects = [row for row in store.projects.values() if row.id not in excluded]
        return BacklogFilters(
            organizations=[
                OrganizationRef(id=row.id, login=row.login) for row in store.organizations.values()
            ],
            repositories=repositories,
            projects=projects,
            statuses=_options(
                option.name for row in projects for option in self._status_field(row.id).options
            ),
            labels=_options(label.name for row in repositories for label in store.labels[row.id]),
            milestones=_options(
                item.title for row in repositories for item in store.milestones[row.id]
            ),
        )

    async def repository_options(self, repository_id: uuid.UUID) -> RepositoryOptions:
        labels = find(self.store.labels, repository_id, "Repository")
        return RepositoryOptions(
            labels=[label for label in labels if not label.name.startswith(ASSIGNEE_PREFIX)],
            milestones=self.store.milestones[repository_id],
        )

    async def list_tasks(self, query: TaskQuery) -> Page[TaskSummary]:
        rows = [task for task in self._visible_tasks() if self._matches(task, query)]
        keys = {
            "updated": lambda task: task.updated_at,
            "created": lambda task: task.created_at,
            "title": lambda task: task.title.lower(),
            "number": lambda task: task.number or 0,
        }
        rows.sort(key=keys[query.sort], reverse=query.order == "desc")
        return paginate(rows, query)

    @staticmethod
    def _matches(task: TaskDetail, query: TaskQuery) -> bool:
        words = (query.q or "").lower().split()
        text = f"{task.title} {task.body} #{task.number}".lower()
        project_ids = {item.project.id for item in task.project_items}
        label_keys = {name_key(label.name) for label in task.labels}
        assignee_ids = {person.id for person in task.assignees}
        return (
            all(word in text for word in words)
            and query.state in ("all", task.state)
            and (not query.org or task.organization.id in query.org)
            and (not query.repo or bool(task.repository and task.repository.id in query.repo))
            and (not query.project or not project_ids.isdisjoint(query.project))
            and (not query.status or bool(task.status and name_key(task.status) in query.status))
            and label_keys.issuperset(query.label)
            and (
                not query.milestone
                or bool(task.milestone and name_key(task.milestone.title) in query.milestone)
            )
            and (not query.assignee or not assignee_ids.isdisjoint(query.assignee))
        )

    async def get_task(self, task_id: uuid.UUID) -> TaskDetail:
        return find(self.store.tasks, task_id, "Task")

    def _touch(
        self,
        user: CurrentUser,
        task: TaskDetail,
        field: str,
        before: str | None,
        after: str | None,
    ) -> None:
        """What a real change leaves behind: a new timestamp, history and audit."""
        task.updated_at = now()
        self.store.events.setdefault(task.id, []).insert(
            0,
            TaskEvent(
                id=uuid.uuid4().hex,
                actor=self.store.account_name(user.id),
                field=field,
                before=before,
                after=after,
                created_at=task.updated_at,
            ),
        )
        self.store.record(
            user, "task", task.id, task.title, "update", {field: before}, {field: after}
        )

    @staticmethod
    def _require_github(task: TaskDetail) -> None:
        if task.title.startswith(FAILURE_MARK):
            raise github_failed("Resource not accessible by integration")

    def _pick_labels(
        self, repository_id: uuid.UUID, label_ids: list[uuid.UUID], people: list[PersonRef]
    ) -> list[Label]:
        """The chosen labels plus `assignee:<slug>` for everyone without GitHub."""
        known = self.store.labels[repository_id]
        chosen = [label for label in known if label.id in label_ids]
        for person in people:
            if person.github_login:
                continue
            name = ASSIGNEE_PREFIX + _slug(person.name)
            label = next((row for row in known if row.name == name), None)
            if label is None:
                label = Label(id=uuid.uuid4(), name=name, color="ededed")
                known.append(label)
            chosen.append(label)
        return chosen

    async def create_task(self, user: CurrentUser, data: TaskCreate) -> TaskDetail:
        store = self.store
        repository = find(store.repositories, data.repository_id, "Repository")
        organization = store.organizations[repository.organization_id]
        numbers = [
            task.number or 0
            for task in store.tasks.values()
            if task.repository and task.repository.id == repository.id
        ]
        number = max(numbers, default=0) + 1
        people = [store.person_ref(person_id) for person_id in data.assignee_ids]
        created_at = now()
        task = TaskDetail(
            id=uuid.uuid4(),
            kind="issue",
            number=number,
            title=data.title,
            state="open",
            organization=OrganizationRef(id=organization.id, login=organization.login),
            repository=repository,
            labels=self._pick_labels(repository.id, data.label_ids, people),
            assignees=people,
            milestone=self._milestone(repository.id, data.milestone_id),
            status=None,
            comments_count=0,
            created_at=created_at,
            updated_at=created_at,
            body=data.body,
            author=user.github_login or "orbit-app[bot]",
            github_url=f"https://github.com/{organization.login}/{repository.name}/issues/{number}",
            project_items=[],
        )
        self._require_github(task)
        store.tasks[task.id] = task
        if data.project_id:
            await self.add_to_project(user, task.id, data.project_id)
        store.record(user, "task", task.id, task.title, "create", after={"title": task.title})
        return task

    def _milestone(self, repository_id: uuid.UUID, milestone_id: uuid.UUID | None):
        if milestone_id is None:
            return None
        for milestone in self.store.milestones[repository_id]:
            if milestone.id == milestone_id:
                return milestone
        raise not_found("Milestone")

    async def update_task(
        self, user: CurrentUser, task_id: uuid.UUID, data: TaskUpdate
    ) -> TaskDetail:
        task = find(self.store.tasks, task_id, "Task")
        self._require_github(task)
        if task.title.startswith(CONFLICT_MARK) and task_id not in self.conflicted:
            self.conflicted.add(task_id)
            task.body += "\n\nThis line was added in GitHub a moment ago."
            task.updated_at = now()
        if data.expected_updated_at != task.updated_at:
            raise conflict(task)

        sent = data.model_fields_set
        if "title" in sent and data.title:
            before, task.title = task.title, data.title
            self._touch(user, task, "title", before, task.title)
        if "body" in sent and data.body is not None:
            before, task.body = task.body, data.body
            self._touch(user, task, "body", before, task.body)
        if task.repository is None:
            if sent & {"state", "label_ids", "assignee_ids", "milestone_id"}:
                raise ApiError(409, "draft_not_supported", "GitHub drafts have no such field")
            return task
        if "state" in sent and data.state:
            before, task.state = task.state, data.state
            self._touch(user, task, "state", before, task.state)
        if "milestone_id" in sent:
            before = task.milestone
            task.milestone = self._milestone(task.repository.id, data.milestone_id)
            self._touch(
                user,
                task,
                "milestone",
                before.title if before else None,
                task.milestone.title if task.milestone else None,
            )
        self._update_people_and_labels(user, task, data)
        return task

    def _update_people_and_labels(
        self, user: CurrentUser, task: TaskDetail, data: TaskUpdate
    ) -> None:
        """Together, because a person without GitHub is a label in GitHub."""
        old_people = [person.name for person in task.assignees]
        old_labels = [label.name for label in task.labels]
        if data.assignee_ids is not None:
            task.assignees = [self.store.person_ref(person_id) for person_id in data.assignee_ids]
        label_ids = data.label_ids
        if label_ids is None:
            label_ids = [
                label.id for label in task.labels if not label.name.startswith(ASSIGNEE_PREFIX)
            ]
        task.labels = self._pick_labels(task.repository.id, label_ids, task.assignees)
        for field, before, after in (
            ("assignees", old_people, [person.name for person in task.assignees]),
            ("labels", old_labels, [label.name for label in task.labels]),
        ):
            if before != after:
                self._touch(user, task, field, ", ".join(before), ", ".join(after))

    async def list_comments(self, task_id: uuid.UUID) -> list[Comment]:
        find(self.store.tasks, task_id, "Task")
        return self.store.comments.get(task_id, [])

    async def add_comment(
        self, user: CurrentUser, task_id: uuid.UUID, data: CommentCreate
    ) -> Comment:
        task = find(self.store.tasks, task_id, "Task")
        self._require_github(task)
        body = data.body
        if user.github_login is None:
            body += f"\n\n_via platform by {self.store.account_name(user.id)}_"
        comment = Comment(
            id=uuid.uuid4(),
            author=user.github_login or "orbit-app[bot]",
            body=body,
            created_at=now(),
        )
        self.store.comments.setdefault(task_id, []).append(comment)
        task.comments_count += 1
        task.updated_at = comment.created_at
        self.store.record(
            user, "comment", comment.id, task.title, "create", after={"task": task.title}
        )
        return comment

    async def history(self, task_id: uuid.UUID) -> list[TaskEvent]:
        find(self.store.tasks, task_id, "Task")
        return self.store.events.get(task_id, [])

    def _status_field(self, project_id: uuid.UUID) -> ProjectField:
        fields = find(self.store.project_fields, project_id, "Project")
        return next(field for field in fields if field.name == "Status")

    def _refresh_status(self, task: TaskDetail) -> None:
        task.status = None
        if task.project_items:
            item = task.project_items[0]
            field = self._status_field(item.project.id)
            names = {option.id: option.name for option in field.options}
            task.status = names.get(item.values.get(field.id))

    def _find_item(self, item_id: uuid.UUID) -> tuple[TaskDetail, ProjectItem]:
        for task in self.store.tasks.values():
            for item in task.project_items:
                if item.id == item_id:
                    return task, item
        raise not_found("Project item")

    async def add_to_project(
        self, user: CurrentUser, task_id: uuid.UUID, project_id: uuid.UUID
    ) -> ProjectItem:
        task = find(self.store.tasks, task_id, "Task")
        project = find(self.store.projects, project_id, "Project")
        self._require_github(task)
        if any(item.project.id == project_id for item in task.project_items):
            raise ApiError(409, "already_exists", "The task is already in this project")
        item = ProjectItem(
            id=uuid.uuid4(),
            project=project,
            fields=self.store.project_fields[project_id],
            values={},
        )
        task.project_items.append(item)
        self._touch(user, task, "project", None, project.title)
        return item

    async def update_project_item(
        self, user: CurrentUser, item_id: uuid.UUID, data: ProjectItemUpdate
    ) -> ProjectItem:
        task, item = self._find_item(item_id)
        self._require_github(task)
        field = next((row for row in item.fields if row.id == data.field_id), None)
        if field is None:
            raise not_found("Project field")
        names = {option.id: option.name for option in field.options}
        if names and data.value is not None and data.value not in names:
            raise ApiError(422, "invalid", "Unknown option", field="value")
        if task.title.startswith(CONFLICT_MARK) and item.id not in self.conflicted:
            self.conflicted.add(item.id)
            known = (item.values.get(field.id), data.value)
            others = tuple(names) or VALUES_FROM_GITHUB[field.type]
            item.values[field.id] = next(value for value in others if value not in known)
            self._refresh_status(task)
        before = item.values.get(field.id)
        if before == data.value:
            return item
        if before != data.expected_value:
            raise conflict(task)
        item.values[field.id] = data.value
        self._refresh_status(task)

        def shown(value: str | float | None) -> str | None:
            if isinstance(value, float) and value.is_integer():
                return str(int(value))
            return None if value is None else names.get(value, str(value))

        self._touch(user, task, field.name, shown(before), shown(data.value))
        return item

    async def remove_project_item(self, user: CurrentUser, item_id: uuid.UUID) -> None:
        task, item = self._find_item(item_id)
        self._require_github(task)
        if task.kind == "draft":
            del self.store.tasks[task.id]
            self.store.record(
                user, "task", task.id, task.title, "delete", before={"title": task.title}
            )
            return
        task.project_items.remove(item)
        self._refresh_status(task)
        self._touch(user, task, "project", item.project.title, None)

    def _cards(self, project_id: uuid.UUID) -> dict[str | None, list[BoardCard]]:
        field = self._status_field(project_id)
        cards: dict[str | None, list[BoardCard]] = {None: []}
        cards.update({option.id: [] for option in field.options})
        for task in self._visible_tasks():
            for item in task.project_items:
                if item.project.id == project_id:
                    summary = TaskSummary.model_validate(task).model_dump()
                    cards[item.values.get(field.id)].append(BoardCard(**summary, item_id=item.id))
        for column in cards.values():
            column.sort(key=lambda card: card.updated_at, reverse=True)
        return cards

    async def board(self, project_id: uuid.UUID) -> Board:
        project = find(self.store.projects, project_id, "Project")
        field = self._status_field(project_id)
        names = {option.id: option.name for option in field.options}
        columns = [
            BoardColumn(
                option_id=option_id,
                name=names.get(option_id),
                cards=paginate(cards, ColumnQuery()),
            )
            for option_id, cards in self._cards(project_id).items()
            if option_id is not None or cards
        ]
        return Board(project=project, status_field_id=field.id, columns=columns)

    async def board_column(self, project_id: uuid.UUID, query: ColumnQuery) -> Page[BoardCard]:
        cards = self._cards(project_id)
        if query.option_id not in cards:
            raise not_found("Column")
        return paginate(cards[query.option_id], query)
