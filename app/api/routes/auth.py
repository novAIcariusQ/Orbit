"""Sign-in, sign-out and the current session."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from app.api.deps import Admin, Member, OptionalUser
from app.api.errors import ApiError
from app.api.schemas.auth import (
    AdminLogin,
    EmailCodeRequest,
    EmailVerify,
    PasswordChange,
    Session,
    SessionUpdate,
    TotpConfirm,
    TotpDisable,
    TotpSetup,
)
from app.core.config import get_settings
from app.services.auth import AuthService, IssuedSession

router = APIRouter(tags=["auth"])
Service = Annotated[AuthService, Depends()]
DEFAULT_PAGE = "/backlog"


def _set_session_cookie(request: Request, response: Response, issued: IssuedSession) -> None:
    response.set_cookie(
        get_settings().session_cookie_name,
        issued.session_id,
        max_age=issued.max_age_seconds,
        httponly=True,
        samesite="lax",
        # Plain http exists only on a developer's machine.
        secure=get_settings().is_production or request.url.scheme == "https",
    )


def _own_path(path: str) -> str:
    """Only paths inside the platform, so sign-in never redirects to another site."""
    is_own = path.startswith("/") and not path.startswith("//") and "\\" not in path
    return path if is_own else DEFAULT_PAGE


@router.get("/session", response_model=Session)
async def read_session(user: OptionalUser, auth: Service) -> Session:
    """Called first on every page load. A guest gets `{"user": null}`, not a 401."""
    return Session(user=await auth.describe(user) if user else None)


@router.patch("/session", status_code=204, response_model=None)
async def update_session(data: SessionUpdate, user: Member, auth: Service) -> None:
    await auth.set_locale(user, data.locale)


@router.post("/auth/logout", status_code=204, response_model=None)
async def logout(request: Request, response: Response, auth: Service) -> None:
    name = get_settings().session_cookie_name
    if session_id := request.cookies.get(name):
        await auth.logout(session_id)
    response.delete_cookie(name)


@router.get("/auth/github/start", status_code=302, response_class=RedirectResponse)
async def github_start(auth: Service, next: str = DEFAULT_PAGE) -> str:
    return await auth.github_authorize_url(_own_path(next))


@router.get("/auth/github/callback", status_code=302, response_class=RedirectResponse)
async def github_callback(
    request: Request, auth: Service, code: str = "", state: str = ""
) -> RedirectResponse:
    """The browser is on this address itself, so errors go back to the login page."""
    try:
        issued, next_path = await auth.github_callback(code, state)
    except ApiError as error:
        query = urlencode({"error": error.payload["code"]})
        return RedirectResponse(f"/login?{query}", status_code=302)
    response = RedirectResponse(_own_path(next_path), status_code=302)
    _set_session_cookie(request, response, issued)
    return response


@router.post("/auth/email/request", status_code=202, response_model=None)
async def request_email_code(data: EmailCodeRequest, request: Request, auth: Service) -> None:
    """The answer is the same for known and unknown addresses."""
    await auth.request_email_code(data.email, request.client.host if request.client else "")


@router.post("/auth/email/verify", status_code=204, response_model=None)
async def verify_email(
    data: EmailVerify, request: Request, response: Response, auth: Service
) -> None:
    _set_session_cookie(request, response, await auth.verify_email(data))


@router.post("/auth/admin/login", status_code=204, response_model=None)
async def admin_login(
    data: AdminLogin, request: Request, response: Response, auth: Service
) -> None:
    """On `totp_required` the browser asks for the code and repeats the request."""
    client_ip = request.client.host if request.client else ""
    _set_session_cookie(request, response, await auth.admin_login(data, client_ip))


@router.post("/auth/admin/password", status_code=204, response_model=None)
async def change_password(data: PasswordChange, admin: Admin, auth: Service) -> None:
    await auth.change_password(admin, data)


@router.post("/auth/admin/totp", response_model=TotpSetup)
async def totp_setup(admin: Admin, auth: Service) -> TotpSetup:
    return await auth.totp_setup(admin)


@router.post("/auth/admin/totp/enable", status_code=204, response_model=None)
async def totp_enable(data: TotpConfirm, admin: Admin, auth: Service) -> None:
    await auth.totp_enable(admin, data.code)


@router.post("/auth/admin/totp/disable", status_code=204, response_model=None)
async def totp_disable(data: TotpDisable, admin: Admin, auth: Service) -> None:
    await auth.totp_disable(admin, data.password)
