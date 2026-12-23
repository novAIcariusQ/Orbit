"""Made-up organisations, people and 5,000 tasks, the same on every start."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta

from app.api.schemas.admin import Account, GithubOrganization, GithubSource, SyncError
from app.api.schemas.backlog import (
    Comment,
    FieldOption,
    Label,
    Milestone,
    OrganizationRef,
    ProjectField,
    ProjectItem,
    ProjectRef,
    RepositoryRef,
    TaskDetail,
)
from app.api.schemas.common import PersonRef
from app.api.schemas.graph import Department, GraphEdge, GraphNode, RelationType
from app.api.schemas.people import DepartmentRef, Person
from app.api.schemas.proposals import ProposalDetail
from devserver.store import Credentials, Store, now

TASK_COUNT = 5000

# Cyrillic imported from GitHub must be shown as is, so some rows carry it.
CYRILLIC_TITLE = (
    "\u0418\u0441\u043f\u0440\u0430\u0432\u0438\u0442\u044c login redirect "
    "\u043f\u043e\u0441\u043b\u0435 OAuth"
)
CYRILLIC_LABEL = "\u0441\u0440\u043e\u0447\u043d\u043e"

ORGANIZATIONS = {
    "orbit-labs": ["platform-api", "web-client", "infra", "docs"],
    "orbit-studio": ["brand-site", "mobile-shell", "design-tokens"],
}
PROJECTS = {"Platform roadmap": "orbit-labs", "Studio board": "orbit-studio"}
STATUSES = ["Backlog", "Ready", "In progress", "In review", "Done"]
LABELS = {"bug": "d73a4a", "enhancement": "a2eeef", "documentation": "0075ca", "security": "b60205"}
MILESTONES = ["v1.0", "v1.1", "Later"]

VERBS = ["Fix", "Add", "Refactor", "Document", "Remove", "Speed up", "Test", "Review"]
SUBJECTS = [
    "login redirect",
    "webhook retries",
    "board column paging",
    "Portuguese copy",
    "session expiry",
    "label colours",
    "nightly backup",
    "rate-limit queue",
    "guest page",
    "avatar cache",
]
CONTEXTS = ["on phones", "for guests", "in Safari", "after sync", "for admins", "under load"]

BODY = """## Context

The current behaviour is **confusing** for people who open the page from a phone.

- [x] Reproduce the problem
- [ ] Agree on the expected result
- [ ] Ship the change

| Browser | Result |
|---|---|
| Chrome | works |
| Safari | fails |

```js
const page = await openPage("/backlog");
```

See the [GitHub docs](https://docs.github.com) for details.
"""

GITHUB_PEOPLE = [
    ("Ana Souza", "anasouza", "Backend engineer"),
    ("Bruno Lima", "brunolima", "Frontend engineer"),
    ("Carla Mendes", "carlamendes", "Product manager"),
    ("Diego Rocha", "diegorocha", "DevOps engineer"),
    ("Elena Costa", "elenacosta", "Designer"),
    ("Felix Braun", "felixbraun", "Backend engineer"),
    ("Grace Kim", "gracekim", "QA engineer"),
    ("\u041e\u043b\u0435\u0433 Petrov", "olegpetrov", "Data engineer"),
]
MANUAL_PEOPLE = [
    ("Helena Dias", "Legal adviser"),
    ("Igor Nunes", "Accountant"),
    ("Joana Reis", "Office manager"),
]
SKILLS = ["python", "javascript", "postgres", "figma", "docker", "testing", "writing"]


class Seeder:
    def __init__(self) -> None:
        self.random = random.Random(7)
        self.store = Store()
        self.started = now()

    def new_id(self) -> uuid.UUID:
        return uuid.UUID(int=self.random.getrandbits(128), version=4)

    def past(self, max_days: int) -> datetime:
        return self.started - timedelta(minutes=self.random.randint(5, max_days * 24 * 60))

    def run(self) -> Store:
        self._people()
        self._accounts()
        self._github()
        self._tasks()
        self._graph()
        self._proposals()
        return self.store

    def _people(self) -> None:
        rows: list[tuple[str, str | None, str]] = list(GITHUB_PEOPLE)
        rows += [(name, None, title) for name, title in MANUAL_PEOPLE]
        for name, login, title in rows:
            slug = login or name.lower().replace(" ", ".")
            person = Person(
                id=self.new_id(),
                name=name,
                github_login=login,
                email=f"{slug}@example.org",
                telegram=f"@{slug.replace('.', '_')}",
                title=title,
                skills=self.random.sample(SKILLS, 3),
                has_access=False,
            )
            self.store.people[person.id] = person

    def _person(self, name: str) -> Person:
        return next(person for person in self.store.people.values() if person.name == name)

    def _accounts(self) -> None:
        self._account("Ana Souza", github_login="anasouza")
        self._account("Helena Dias", email="helena.dias@example.org")
        self._account(
            "Carla Mendes",
            email="admin@example.org",
            role="admin",
            login="admin",
            password="orbit-dev-admin",
        )
        self._account("Diego Rocha", github_login="diegorocha", is_active=False)

    def _account(
        self,
        name: str,
        *,
        github_login: str | None = None,
        email: str | None = None,
        role: str = "member",
        is_active: bool = True,
        login: str | None = None,
        password: str | None = None,
    ) -> None:
        person = self._person(name)
        person.has_access = is_active
        account = Account(
            id=self.new_id(),
            github_login=github_login,
            email=email,
            role=role,
            is_active=is_active,
            last_login_at=self.past(20),
            created_at=self.past(90),
        )
        self.store.accounts[account.id] = account
        self.store.credentials[account.id] = Credentials(
            person_id=person.id, login=login, password=password
        )

    def _github(self) -> None:
        for login, repositories in ORGANIZATIONS.items():
            organization = GithubOrganization(
                id=self.new_id(),
                login=login,
                webhook_status="ok" if login == "orbit-labs" else "failing",
                webhook_last_at=self.past(1),
                last_synced_at=self.past(1),
                repositories=[
                    GithubSource(id=self.new_id(), name=name, is_excluded=name == "docs")
                    for name in repositories
                ],
                projects=[
                    GithubSource(id=self.new_id(), name=title, is_excluded=False)
                    for title, owner in PROJECTS.items()
                    if owner == login
                ],
            )
            self.store.organizations[organization.id] = organization
            for source in organization.repositories:
                self._repository(organization, source)
            for source in organization.projects:
                self._project(organization, source)
        self.store.sync_errors = [
            SyncError(
                id=self.new_id(),
                source=f"orbit-studio/{name}",
                message=message,
                created_at=self.past(5),
            )
            for name, message in [
                ("brand-site", "Webhook delivery failed: connection timed out"),
                ("mobile-shell", "GraphQL: Something went wrong while executing your query"),
            ]
        ]

    def _repository(self, organization: GithubOrganization, source: GithubSource) -> None:
        store = self.store
        store.repositories[source.id] = RepositoryRef(
            id=source.id, name=source.name, organization_id=organization.id
        )
        store.labels[source.id] = [
            Label(id=self.new_id(), name=name, color=color) for name, color in LABELS.items()
        ]
        if source.name == "platform-api":
            store.labels[source.id].append(
                Label(id=self.new_id(), name=CYRILLIC_LABEL, color="fbca04")
            )
        store.milestones[source.id] = [
            Milestone(id=self.new_id(), title=title) for title in MILESTONES
        ]

    def _project(self, organization: GithubOrganization, source: GithubSource) -> None:
        def options(names: list[str]) -> list[FieldOption]:
            return [FieldOption(id=f"{self.random.getrandbits(32):08x}", name=n) for n in names]

        def node_id() -> str:
            return f"PVTF_{self.random.getrandbits(48):012x}"

        self.store.projects[source.id] = ProjectRef(
            id=source.id, title=source.name, organization_id=organization.id
        )
        self.store.project_fields[source.id] = [
            ProjectField(
                id=node_id(), name="Status", type="single_select", options=options(STATUSES)
            ),
            ProjectField(
                id=node_id(),
                name="Priority",
                type="single_select",
                options=options(["High", "Medium", "Low"]),
            ),
            ProjectField(
                id=node_id(),
                name="Iteration",
                type="iteration",
                options=options(["Sprint 1", "Sprint 2", "Sprint 3"]),
            ),
            ProjectField(id=node_id(), name="Due date", type="date"),
            ProjectField(id=node_id(), name="Estimate", type="number"),
            ProjectField(id=node_id(), name="Notes", type="text"),
        ]

    def _tasks(self) -> None:
        repositories = [
            (organization, self.store.repositories[source.id])
            for organization in self.store.organizations.values()
            for source in organization.repositories
        ]
        people = list(self.store.people.values())
        numbers = dict.fromkeys(self.store.repositories, 0)
        for index in range(TASK_COUNT):
            organization, repository = self.random.choice(repositories)
            is_draft = index % 40 == 39
            if not is_draft:
                numbers[repository.id] += 1
            self._task(
                index,
                organization,
                None if is_draft else repository,
                numbers[repository.id],
                people,
            )

    def _task(
        self,
        index: int,
        organization: GithubOrganization,
        repository: RepositoryRef | None,
        number: int,
        people: list[Person],
    ) -> None:
        pick = self.random
        created_at = self.past(400)
        updated_at = created_at + (self.started - created_at) * pick.random()
        labels = self.store.labels[repository.id] if repository else []
        task = TaskDetail(
            id=self.new_id(),
            kind="issue" if repository else "draft",
            number=number if repository else None,
            title=self._title(index),
            state="closed" if repository and pick.random() < 0.3 else "open",
            organization=OrganizationRef(id=organization.id, login=organization.login),
            repository=repository,
            labels=pick.sample(labels, pick.randint(0, 2)) if labels else [],
            assignees=[
                PersonRef.model_validate(person)
                for person in pick.sample(people, pick.choice([0, 1, 1, 2]))
            ],
            milestone=pick.choice([None, *self.store.milestones[repository.id]])
            if repository
            else None,
            status=None,
            comments_count=0,
            created_at=created_at,
            updated_at=updated_at,
            body=BODY if index % 3 else "",
            author=pick.choice(GITHUB_PEOPLE)[1],
            github_url=f"https://github.com/{organization.login}/{repository.name}/issues/{number}"
            if repository
            else None,
            project_items=[],
        )
        if repository is None or pick.random() < 0.7:
            self._add_to_project(task, organization)
        self._comments(task)
        self.store.tasks[task.id] = task

    def _title(self, index: int) -> str:
        """The first tasks trigger special answers, see devserver/backlog.py."""
        special = [
            "[conflict] Saving this task shows the conflict dialog once",
            "[github-down] GitHub rejects every change of this task",
            CYRILLIC_TITLE,
        ]
        if index < len(special):
            return special[index]
        pick = self.random.choice
        return f"{pick(VERBS)} {pick(SUBJECTS)} {pick(CONTEXTS)}"

    def _add_to_project(self, task: TaskDetail, organization: GithubOrganization) -> None:
        pick = self.random
        source = organization.projects[0]
        fields = self.store.project_fields[source.id]
        status, priority, iteration, due, estimate, _ = fields
        chosen = pick.choice([None, *status.options, *status.options])
        values = {
            status.id: chosen.id if chosen else None,
            priority.id: pick.choice(priority.options).id,
            iteration.id: pick.choice([None, *(option.id for option in iteration.options)]),
            due.id: (self.started + timedelta(days=pick.randint(-20, 60))).date().isoformat(),
            estimate.id: float(pick.choice([1, 2, 3, 5, 8])),
        }
        task.status = chosen.name if chosen else None
        task.project_items = [
            ProjectItem(
                id=self.new_id(),
                project=self.store.projects[source.id],
                fields=fields,
                values=values,
            )
        ]

    def _comments(self, task: TaskDetail) -> None:
        if task.kind == "draft":
            return
        comments = [
            Comment(
                id=self.new_id(),
                author=self.random.choice(GITHUB_PEOPLE)[1],
                body=self.random.choice(
                    ["Looks good to me.", "Can we split this?", "Reproduced on **iOS 18**."]
                ),
                created_at=task.created_at + timedelta(hours=position + 1),
            )
            for position in range(self.random.choice([0, 0, 1, 3]))
        ]
        self.store.comments[task.id] = comments
        task.comments_count = len(comments)

    def _graph(self) -> None:
        names = [
            ("manages", "gerencia", True, "thick"),
            ("part of", "faz parte de", True, "solid"),
            ("works with", "trabalha com", False, "dashed"),
            ("reports to", "responde a", True, "solid"),
        ]
        types = [
            RelationType(
                id=self.new_id(),
                name_en=en,
                name_pt=pt,
                directed=directed,
                line_style=style,
                is_builtin=True,
            )
            for en, pt, directed, style in names
        ]
        self.store.relation_types = {item.id: item for item in types}
        manages, part_of, works_with, reports_to = types

        company = self._department("Orbit", None, "Carla Mendes", 0, 0)
        engineering = self._department("Engineering", company, "Ana Souza", -260, 180)
        self._department("Platform", engineering, "Felix Braun", -420, 360)
        design = self._department("Design", company, "Elena Costa", 260, 180)

        ana = self._person_node("Ana Souza", engineering, -260, 340)
        bruno = self._person_node("Bruno Lima", engineering, -120, 460)
        elena = self._person_node("Elena Costa", design, 260, 340)
        self._edge(ana, engineering, manages)
        self._edge(bruno, engineering, part_of)
        self._edge(bruno, ana, reports_to)
        self._edge(bruno, elena, works_with, "Design system")

    def _add_node(self, node: GraphNode) -> GraphNode:
        self.store.nodes[node.id] = node
        return node

    def _department(
        self, name: str, parent: GraphNode | None, head: str, x: float, y: float
    ) -> GraphNode:
        department = Department(
            id=self.new_id(),
            name=name,
            description=f"{name} department",
            parent_id=parent.department.id if parent else None,
            head=PersonRef.model_validate(self._person(head)),
        )
        return self._add_node(
            GraphNode(id=self.new_id(), kind="department", x=x, y=y, department=department)
        )

    def _person_node(self, name: str, home: GraphNode, x: float, y: float) -> GraphNode:
        person = self._person(name)
        person.departments = [DepartmentRef(id=home.department.id, name=home.department.name)]
        ref = PersonRef.model_validate(person)
        return self._add_node(GraphNode(id=self.new_id(), kind="person", x=x, y=y, person=ref))

    def _edge(
        self, start: GraphNode, end: GraphNode, kind: RelationType, description: str | None = None
    ) -> None:
        edge = GraphEdge(
            id=self.new_id(),
            from_node_id=start.id,
            to_node_id=end.id,
            type_id=kind.id,
            description=description,
        )
        self.store.edges[edge.id] = edge

    def _proposals(self) -> None:
        rows = [
            ("task", "Dark spots on the printed report", "Marta"),
            ("idea", "Weekly digest of closed tasks", None),
            ("org_change", "Move QA into Engineering", "Rui"),
        ]
        for kind, title, author in rows:
            proposal = ProposalDetail(
                id=self.new_id(),
                type=kind,
                title=title,
                status="new",
                author_name=author,
                created_at=self.past(10),
                body=f"**{title}.** More detail goes here.",
                author_email=f"{author.lower()}@example.org" if author else None,
                created_task_id=None,
                reviews=[],
            )
            self.store.proposals[proposal.id] = proposal
