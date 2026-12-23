"""Sign-in and sessions. Owner: DevOps/Security. See docs/session-contract.md."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.api.errors import not_implemented
from app.api.schemas.auth import (
    AdminLogin,
    EmailVerify,
    PasswordChange,
    SessionUser,
    TotpSetup,
)
from app.services.base import Service


@dataclass(frozen=True)
class CurrentUser:
    """The session contract, section 2."""

    id: uuid.UUID
    role: str
    locale: str
    is_active: bool
    github_login: str | None
    email: str | None
    person_id: uuid.UUID | None
    github_token: str | None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


@dataclass(frozen=True)
class IssuedSession:
    """A new session. The route turns it into a cookie with the required flags."""

    session_id: str
    max_age_seconds: int


class AuthService(Service):
    async def resolve_session(self, session_id: str) -> CurrentUser | None:
        """The user behind a cookie; None when it is unknown, expired or disabled."""
        raise not_implemented("AuthService.resolve_session")

    async def describe(self, user: CurrentUser) -> SessionUser:
        """The user as the interface shows it: name and avatar come from People."""
        raise not_implemented("AuthService.describe")

    async def set_locale(self, user: CurrentUser, locale: str) -> None:
        raise not_implemented("AuthService.set_locale")

    async def logout(self, session_id: str) -> None:
        raise not_implemented("AuthService.logout")

    async def github_authorize_url(self, next_path: str) -> str:
        """GitHub address to send the browser to. Keep `next_path` in a signed state."""
        raise not_implemented("AuthService.github_authorize_url")

    async def github_callback(self, code: str, state: str) -> tuple[IssuedSession, str]:
        """Return the session and the saved `next_path`.

        Raise ApiError(403, "not_allowed", ...) for a login outside the allowlist
        and ApiError(400, "oauth_failed", ...) for a bad state or code.
        """
        raise not_implemented("AuthService.github_callback")

    async def request_email_code(self, email: str) -> None:
        """Mail a 6-digit code and a link to /login/email?token=<token>.

        Return normally for an unknown address too, in about the same time.
        """
        raise not_implemented("AuthService.request_email_code")

    async def verify_email(self, data: EmailVerify) -> IssuedSession:
        """Raise ApiError(400, "code_invalid", ...) for a wrong, used or old code."""
        raise not_implemented("AuthService.verify_email")

    async def admin_login(self, data: AdminLogin) -> IssuedSession:
        """Errors, all through ApiError:

        401 "bad_credentials" - wrong login or password;
        401 "totp_required"   - the password is right, 2FA is on, no code was sent;
        401 "totp_invalid"    - wrong 2FA code;
        429 `too_many_requests(seconds)` - locked after five failures.
        """
        raise not_implemented("AuthService.admin_login")

    async def change_password(self, user: CurrentUser, data: PasswordChange) -> None:
        """Raise ApiError(400, "bad_credentials", ..., field="current_password")."""
        raise not_implemented("AuthService.change_password")

    async def totp_setup(self, user: CurrentUser) -> TotpSetup:
        """A new secret that stays inactive until `totp_enable` confirms it."""
        raise not_implemented("AuthService.totp_setup")

    async def totp_enable(self, user: CurrentUser, code: str) -> None:
        """Raise ApiError(400, "totp_invalid", ..., field="code") for a wrong code."""
        raise not_implemented("AuthService.totp_enable")

    async def totp_disable(self, user: CurrentUser, password: str) -> None:
        """Raise ApiError(400, "bad_credentials", ..., field="password")."""
        raise not_implemented("AuthService.totp_disable")
