"""Put the in-memory services in place of the real ones."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI

from app.services.access import AccessService, AuditService
from app.services.auth import AuthService
from app.services.backlog import BacklogService
from app.services.base import Service
from app.services.github import GithubService
from app.services.graph import GraphService
from app.services.people import PeopleService
from app.services.proposals import ProposalService
from app.services.sharing import SharingService
from devserver.access import DevAccess, DevAudit, DevSharing
from devserver.auth import DevAuth
from devserver.backlog import DevBacklog
from devserver.github import DevGithub
from devserver.graph import DevGraph
from devserver.people import DevPeople
from devserver.proposals import DevProposals
from devserver.seed import Seeder

MODULES: dict[str, type[Service]] = {
    "auth": AuthService,
    "access": AccessService,
    "audit": AuditService,
    "sharing": SharingService,
    "backlog": BacklogService,
    "people": PeopleService,
    "proposals": ProposalService,
    "github": GithubService,
    "graph": GraphService,
}


def use_dev_services(app: FastAPI, real: frozenset[str] = frozenset()) -> None:
    """Replace every module except the ones named in `real`."""
    store = Seeder().run()
    backlog = DevBacklog(store)
    services: dict[str, Service] = {
        "auth": DevAuth(store),
        "access": DevAccess(store),
        "audit": DevAudit(store),
        "sharing": DevSharing(store),
        "backlog": backlog,
        "people": DevPeople(store),
        "proposals": DevProposals(store, backlog),
        "github": DevGithub(store),
        "graph": DevGraph(store),
    }
    for name, service in services.items():
        if name not in real:
            app.dependency_overrides[MODULES[name]] = _always(service)


def _always(service: Service) -> Callable[[], Service]:
    """A provider without parameters: FastAPI would read a default as a query field."""
    return lambda: service
