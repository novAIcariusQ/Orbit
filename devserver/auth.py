"""Sign-in without GitHub or mail. The shortcuts are listed in devserver/README.md."""

from __future__ import annotations

import logging
import secrets
import uuid

from app.api.errors import ApiError, too_many_requests
from app.api.schemas.auth import (
    AdminLogin,
    EmailVerify,
    PasswordChange,
    SessionUser,
    TotpSetup,
)
from app.services.auth import AuthService, CurrentUser, IssuedSession
from devserver.store import Store, now

log = logging.getLogger("orbit.devserver")

CODE = "123456"
MEMBER_LOGIN = "anasouza"
MAX_FAILURES = 5
LOCKOUT_SECONDS = 15 * 60
DAY = 24 * 60 * 60


class DevAuth(AuthService):
    def __init__(self, store: Store) -> None:
        self.store = store
        self.mailed: dict[str, str] = {}  # link token -> address
        self.failures = 0

    async def resolve_session(self, session_id: str) -> CurrentUser | None:
        account = self.store.accounts.get(self.store.sessions.get(session_id))
        if account is None or not account.is_active:
            return None
        credentials = self.store.credentials[account.id]
        return CurrentUser(
            id=account.id,
            role=account.role,
            locale=credentials.locale,
            is_active=True,
            github_login=account.github_login,
            email=account.email,
            person_id=credentials.person_id,
            github_token=None,
        )

    async def describe(self, user: CurrentUser) -> SessionUser:
        credentials = self.store.credentials[user.id]
        return SessionUser(
            id=user.id,
            name=self.store.account_name(user.id),
            role=user.role,
            locale=user.locale,
            github_login=user.github_login,
            email=user.email,
            person_id=user.person_id,
            has_password=credentials.password is not None,
            totp_enabled=credentials.totp_enabled,
        )

    async def set_locale(self, user: CurrentUser, locale: str) -> None:
        self.store.credentials[user.id].locale = locale

    async def logout(self, session_id: str) -> None:
        self.store.sessions.pop(session_id, None)

    def _issue(self, account_id: uuid.UUID) -> IssuedSession:
        account = self.store.accounts[account_id]
        account.last_login_at = now()
        session_id = secrets.token_urlsafe(32)
        self.store.sessions[session_id] = account_id
        return IssuedSession(session_id, DAY // 2 if account.role == "admin" else 14 * DAY)

    async def github_authorize_url(self, next_path: str) -> str:
        return f"/api/auth/github/callback?code=dev&state={next_path}"

    async def github_callback(self, code: str, state: str) -> tuple[IssuedSession, str]:
        for account in self.store.accounts.values():
            if account.github_login == MEMBER_LOGIN and account.is_active:
                return self._issue(account.id), state
        raise ApiError(403, "not_allowed", "The login is not on the allowlist")

    async def request_email_code(self, email: str, client_ip: str = "") -> None:
        token = secrets.token_urlsafe(32)
        self.mailed[token] = email.lower()
        log.info("mail to %s: code %s or /login/email?token=%s", email, CODE, token)

    async def verify_email(self, data: EmailVerify) -> IssuedSession:
        email = None
        if data.token:
            email = self.mailed.pop(data.token, None)
        elif data.code == CODE:
            email = data.email.lower()
        for account in self.store.accounts.values():
            if email and account.is_active and account.email == email:
                return self._issue(account.id)
        raise ApiError(400, "code_invalid", "Wrong, used or expired code")

    async def admin_login(self, data: AdminLogin, client_ip: str = "") -> IssuedSession:
        if self.failures >= MAX_FAILURES:
            raise too_many_requests(LOCKOUT_SECONDS)
        for account_id, credentials in self.store.credentials.items():
            if credentials.login == data.login and credentials.password == data.password:
                if credentials.totp_enabled and data.totp_code is None:
                    raise ApiError(401, "totp_required", "2FA code required")
                if credentials.totp_enabled and data.totp_code != CODE:
                    raise ApiError(401, "totp_invalid", "Wrong 2FA code", field="totp_code")
                self.failures = 0
                return self._issue(account_id)
        self.failures += 1
        raise ApiError(401, "bad_credentials", "Wrong login or password")

    def _check_password(self, user: CurrentUser, password: str, field: str) -> None:
        if self.store.credentials[user.id].password != password:
            raise ApiError(400, "bad_credentials", "Wrong password", field=field)

    async def change_password(self, user: CurrentUser, data: PasswordChange) -> None:
        self._check_password(user, data.current_password, "current_password")
        self.store.credentials[user.id].password = data.new_password

    async def totp_setup(self, user: CurrentUser) -> TotpSetup:
        secret = "JBSWY3DPEHPK3PXP"
        return TotpSetup(
            secret=secret, otpauth_uri=f"otpauth://totp/Orbit:admin?secret={secret}&issuer=Orbit"
        )

    async def totp_enable(self, user: CurrentUser, code: str) -> None:
        if code != CODE:
            raise ApiError(400, "totp_invalid", "Wrong 2FA code", field="code")
        self.store.credentials[user.id].totp_enabled = True

    async def totp_disable(self, user: CurrentUser, password: str) -> None:
        self._check_password(user, password, "password")
        self.store.credentials[user.id].totp_enabled = False
