"""All /api routes. Webhooks are not here: they need neither a session nor CSRF."""

from fastapi import APIRouter, Depends

from app.api.deps import require_own_page
from app.api.routes import admin, auth, backlog, graph, people, proposals, sharing

api_router = APIRouter(prefix="/api", dependencies=[Depends(require_own_page)])
for module in (auth, sharing, backlog, people, proposals, admin, graph):
    api_router.include_router(module.router)
