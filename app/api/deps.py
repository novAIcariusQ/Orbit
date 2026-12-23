"""Request dependencies: who is asking, and is the request really from our pages."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.api.errors import ApiError
from app.core.config import get_settings
from app.services.auth import AuthService, CurrentUser

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "X-Orbit-Request"


async def require_own_page(request: Request) -> None:
    """CSRF guard for every /api route.

    Another site cannot add a custom header without a CORS preflight, and CORS is
    closed, so the header alone proves the request came from our own JavaScript.
    """
    if request.method not in SAFE_METHODS and CSRF_HEADER not in request.headers:
        raise ApiError(403, "csrf_failed", f"{CSRF_HEADER} header is missing")


async def get_current_user_optional(
    request: Request, auth: Annotated[AuthService, Depends()]
) -> CurrentUser | None:
    session_id = request.cookies.get(get_settings().session_cookie_name)
    return await auth.resolve_session(session_id) if session_id else None


async def get_current_user(
    user: Annotated[CurrentUser | None, Depends(get_current_user_optional)],
) -> CurrentUser:
    if user is None:
        raise ApiError(401, "not_signed_in", "Sign in first")
    return user


async def require_admin(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    if not user.is_admin:
        raise ApiError(403, "forbidden", "Administrators only")
    return user


OptionalUser = Annotated[CurrentUser | None, Depends(get_current_user_optional)]
Member = Annotated[CurrentUser, Depends(get_current_user)]
Admin = Annotated[CurrentUser, Depends(require_admin)]
