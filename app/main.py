"""FastAPI entry point.

Only the service endpoints /healthz and /readyz live here; docker-compose and CI
call them. The business API is in app/api/ (routes and schemas) and app/services/
(logic). The interface is served by app/web.py from frontend/.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import install_error_handler
from app.api.routes import api_router
from app.api.routes.github_webhook import router as github_webhooks
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.redis import ping_redis
from app.db.session import ping_database
from app.middleware.cyrillic import CyrillicGuardMiddleware
from app.web import install_frontend

log = logging.getLogger("orbit")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging(settings.log_level)
    log.info(
        "starting %s env=%s domain=%s",
        settings.app_name,
        settings.environment,
        settings.domain,
    )
    yield
    log.info("stopped %s", settings.app_name)


app = FastAPI(
    title=f"{settings.app_name} API",
    version="0.1.0",
    description="Internal platform: backlog, people, org graph, proposals.",
    lifespan=lifespan,
    # No auto documentation in production: there is no reason to expose the API map.
    docs_url=None if settings.is_production else "/docs",
    openapi_url=None if settings.is_production else "/openapi.json",
    redoc_url=None,
)

# Middleware order matters: the last one added is the outermost. CORS is added
# last so that even a rejection by the Cyrillic guard carries CORS headers.
app.add_middleware(
    CyrillicGuardMiddleware,
    exempt_prefixes=tuple(settings.cyrillic_exempt_prefixes),
)
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

install_error_handler(app)
app.include_router(api_router)
app.include_router(github_webhooks)


@app.get("/healthz", tags=["service"], summary="Liveness: the process is alive")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@app.get("/readyz", tags=["service"], summary="Readiness: database and Redis respond")
async def readyz(response: Response) -> dict[str, object]:
    checks = {"database": await ping_database(), "redis": await ping_redis()}
    ok = all(checks.values())
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if ok else "degraded", "checks": checks}


install_frontend(app)
