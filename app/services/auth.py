"""Sign-in and sessions. Owner: DevOps/Security. See docs/session-contract.md."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from sqlalchemy import func, select

from app.api.errors import ApiError, too_many_requests
from app.api.schemas.auth import (
    AdminLogin,
    EmailVerify,
    PasswordChange,
    SessionUser,
    TotpSetup,
)
from app.core.config import get_settings
from app.core.jobs import LoginCodeMail, enqueue
from app.core.redis import redis_client
from app.models.user import User
from app.security import password as passwords
from app.security import ratelimit, sessions, tokens
from app.security import totp as totp_util
from app.services.base import Service

log = logging.getLogger("orbit.auth")

GITHUB_AUTHORIZE = "https://github.com/login/oauth/authorize"
GITHUB_ACCESS_TOKEN = "https://github.com/login/oauth/access_token"
GITHUB_USER = "https://api.github.com/user"
GITHUB_SCOPES = "read:user repo project read:org"

EMAIL_CODE_TTL = 15 * 60
PENDING_TOTP_TTL = 15 * 60

LOGIN_IP_PREFIX = "orbit:login:ip:"
EMAIL_CODE_IP_PREFIX = "orbit:email:ip:"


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
        user_id = await sessions.read_session(session_id)
        if user_id is None:
            return None
        user = await self._user_by_id(user_id)
        if user is None or not user.is_active:
            return None
        return self._current_user(user)

    async def describe(self, user: CurrentUser) -> SessionUser:
        """The user as the interface shows it.

        The full name and avatar come from the People card, which the backend
        developer owns; until `persons` lands, the GitHub login or the e-mail
        address stands in for the name.
        """
        row = await self._user_by_id(user.id)
        return SessionUser(
            id=user.id,
            name=user.github_login or user.email or "account",
            role=user.role,
            locale=user.locale,
            github_login=user.github_login,
            email=user.email,
            person_id=user.person_id,
            avatar_url=None,
            has_password=row is not None and row.password_hash is not None,
            totp_enabled=row is not None and row.totp_secret is not None,
        )

    async def set_locale(self, user: CurrentUser, locale: str) -> None:
        row = await self._user_by_id(user.id)
        if row is not None:
            row.locale = locale
            await self.session.commit()

    async def logout(self, session_id: str) -> None:
        user_id = await sessions.read_session(session_id)
        if user_id is not None:
            await sessions.revoke_session(session_id, user_id)

    async def github_authorize_url(self, next_path: str) -> str:
        """GitHub address to send the browser to. `next_path` stays in a signed state."""
        settings = get_settings()
        state = self._sign_state(next_path)
        query = urlencode(
            {
                "client_id": settings.github_client_id,
                "redirect_uri": settings.github_oauth_redirect_uri,
                "scope": GITHUB_SCOPES,
                "state": state,
            }
        )
        return f"{GITHUB_AUTHORIZE}?{query}"

    async def github_callback(self, code: str, state: str) -> tuple[IssuedSession, str]:
        """Return the session and the saved `next_path`.

        Raise ApiError(403, "not_allowed", ...) for a login outside the allowlist
        and ApiError(400, "oauth_failed", ...) for a bad state or code.
        """
        next_path = self._verify_state(state)
        if next_path is None:
            raise ApiError(400, "oauth_failed", "Bad OAuth state")

        settings = get_settings()
        if not code or not settings.github_client_id or not settings.github_client_secret:
            raise ApiError(400, "oauth_failed", "GitHub App is not configured")

        token = await self._exchange_code(code)
        login, user_id = await self._github_identity(token)

        user = await self._user_by_github_login(login)
        if user is None:
            raise ApiError(403, "not_allowed", "The login is not on the allowlist")
        if not user.is_active:
            raise ApiError(403, "not_allowed", "The account is disabled")

        user.github_user_id = user_id
        user.github_token_encrypted = tokens.encrypt_token(token)
        user.github_token_scopes = GITHUB_SCOPES
        user.github_token_updated_at = datetime.now(UTC)
        return await self._issue(user), next_path

    async def request_email_code(self, email: str, client_ip: str) -> None:
        """Mail a 6-digit code and a link to /login/email?token=<token>.

        Return normally for an unknown address too, in about the same time: the
        code is stored for any address, and only a matching account can use it.
        The per-IP limit protects the mailbox from being spammed.
        """
        settings = get_settings()
        limited, retry_after = await ratelimit.hit(
            EMAIL_CODE_IP_PREFIX,
            client_ip,
            settings.email_code_ip_rate_limit_per_hour,
            3600,
        )
        if limited:
            raise too_many_requests(retry_after)

        email_lower = email.lower()
        code = f"{secrets.randbelow(1_000_000):06d}"
        link_token = tokens.random_token(32)

        await redis_client.set(
            self._email_code_key(email_lower), code, ex=settings.login_code_ttl_minutes * 60
        )
        await redis_client.set(
            self._email_link_key(link_token), email_lower, ex=settings.login_code_ttl_minutes * 60
        )
        await enqueue("send_login_code", LoginCodeMail(email_lower, code, link_token))

    async def verify_email(self, data: EmailVerify) -> IssuedSession:
        """Raise ApiError(400, "code_invalid", ...) for a wrong, used or old code."""
        email = await self._consume_email_verification(data)
        user = await self._user_by_email(email) if email else None
        if user is None or not user.is_active:
            raise ApiError(400, "code_invalid", "Wrong, used or expired code")
        return await self._issue(user)

    async def admin_login(self, data: AdminLogin, client_ip: str) -> IssuedSession:
        """Errors, all through ApiError:

        401 "bad_credentials" - wrong login or password;
        401 "totp_required"   - the password is right, 2FA is on, no code was sent;
        401 "totp_invalid"    - wrong 2FA code;
        429 `too_many_requests(seconds)` - locked after five failures, or after
        many failures from one address.
        """
        settings = get_settings()
        blocked, retry_after = await ratelimit.blocked(
            LOGIN_IP_PREFIX, client_ip, settings.login_ip_max_failures
        )
        if blocked:
            raise too_many_requests(retry_after)

        user = await self._user_by_login(data.login)

        if user is not None and user.locked_until is not None:
            remaining = (user.locked_until - datetime.now(UTC)).total_seconds()
            if remaining > 0:
                raise too_many_requests(int(remaining) + 1)

        password_ok = (
            user is not None
            and user.is_active
            and user.password_hash is not None
            and passwords.verify_password(data.password, user.password_hash)
        )

        if not password_ok:
            await ratelimit.hit(
                LOGIN_IP_PREFIX,
                client_ip,
                settings.login_ip_max_failures,
                settings.login_ip_window_minutes * 60,
            )
            await self._register_failure(user)
            raise ApiError(401, "bad_credentials", "Wrong login or password")

        await self._reset_failures(user)

        if user.totp_secret is not None:
            if data.totp_code is None:
                raise ApiError(401, "totp_required", "2FA code required")
            if not totp_util.verify_code(user.totp_secret, data.totp_code):
                raise ApiError(401, "totp_invalid", "Wrong 2FA code", field="totp_code")

        return await self._issue(user)

    async def change_password(self, user: CurrentUser, data: PasswordChange) -> None:
        """Raise ApiError(400, "bad_credentials", ..., field="current_password")."""
        row = await self._user_by_id(user.id)
        if row is None or row.password_hash is None or not passwords.verify_password(
            data.current_password, row.password_hash
        ):
            raise ApiError(400, "bad_credentials", "Wrong password", field="current_password")
        row.password_hash = passwords.hash_password(data.new_password)
        await self.session.commit()

    async def totp_setup(self, user: CurrentUser) -> TotpSetup:
        """A new secret that stays inactive until `totp_enable` confirms it."""
        secret = totp_util.new_secret()
        key = self._pending_totp_key(user.id)
        await redis_client.set(key, secret, ex=PENDING_TOTP_TTL)
        return TotpSetup(
            secret=secret,
            otpauth_uri=totp_util.otpauth_uri(secret, user.github_login or user.email or "admin"),
        )

    async def totp_enable(self, user: CurrentUser, code: str) -> None:
        """Raise ApiError(400, "totp_invalid", ..., field="code") for a wrong code."""
        secret = await redis_client.get(self._pending_totp_key(user.id))
        if secret is None or not totp_util.verify_code(secret, code):
            raise ApiError(400, "totp_invalid", "Wrong 2FA code", field="code")
        row = await self._user_by_id(user.id)
        if row is not None:
            row.totp_secret = secret
            await self.session.commit()
        await redis_client.delete(self._pending_totp_key(user.id))

    async def totp_disable(self, user: CurrentUser, password: str) -> None:
        """Raise ApiError(400, "bad_credentials", ..., field="password")."""
        row = await self._user_by_id(user.id)
        if row is None or row.password_hash is None or not passwords.verify_password(
            password, row.password_hash
        ):
            raise ApiError(400, "bad_credentials", "Wrong password", field="password")
        row.totp_secret = None
        await self.session.commit()

    # ---- helpers ----

    def _current_user(self, user: User) -> CurrentUser:
        return CurrentUser(
            id=user.id,
            role=user.role,
            locale=user.locale,
            is_active=user.is_active,
            github_login=user.github_login,
            email=user.email,
            person_id=user.person_id,
            github_token=tokens.decrypt_token(user.github_token_encrypted),
        )

    async def _issue(self, user: User) -> IssuedSession:
        session_id = tokens.random_token(32)
        user.last_login_at = datetime.now(UTC)
        await self.session.commit()
        await sessions.create_session(session_id, user.id, user.role, user.locale)
        return IssuedSession(session_id, sessions.ttl_seconds(user.role == "admin"))

    async def _register_failure(self, user: User | None) -> None:
        if user is None:
            return
        user.failed_login_count += 1
        if user.failed_login_count >= get_settings().admin_max_failed_logins:
            user.locked_until = datetime.now(UTC) + timedelta(
                minutes=get_settings().admin_lockout_minutes
            )
            user.failed_login_count = 0
        await self.session.commit()

    async def _reset_failures(self, user: User) -> None:
        if user.failed_login_count or user.locked_until:
            user.failed_login_count = 0
            user.locked_until = None
            await self.session.commit()

    async def _user_by_id(self, user_id: uuid.UUID) -> User | None:
        result = await self.session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def _user_by_login(self, login: str) -> User | None:
        result = await self.session.execute(
            select(User).where((User.login == login) | (User.github_login == login))
        )
        return result.scalar_one_or_none()

    async def _user_by_github_login(self, login: str) -> User | None:
        """Never by `User.login`: anyone may own that name on GitHub, "admin" included."""
        result = await self.session.execute(
            select(User).where(func.lower(User.github_login) == login.lower())
        )
        return result.scalar_one_or_none()

    async def _user_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def _exchange_code(self, code: str) -> str:
        settings = get_settings()
        payload = {
            "client_id": settings.github_client_id,
            "client_secret": settings.github_client_secret,
            "code": code,
            "redirect_uri": settings.github_oauth_redirect_uri,
        }
        async with httpx.AsyncClient() as client:
            response = await client.post(
                GITHUB_ACCESS_TOKEN, json=payload, headers={"Accept": "application/json"}
            )
        if response.status_code >= 400 or "access_token" not in response.json():
            raise ApiError(400, "oauth_failed", "GitHub refused the code")
        return response.json()["access_token"]

    async def _github_identity(self, token: str) -> tuple[str, int]:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                GITHUB_USER, headers={"Authorization": f"Bearer {token}"}
            )
        if response.status_code >= 400:
            raise ApiError(400, "oauth_failed", "GitHub did not accept the token")
        payload = response.json()
        return payload["login"], int(payload["id"])

    async def _consume_email_verification(self, data: EmailVerify) -> str | None:
        if data.token:
            key = self._email_link_key(data.token)
            email = await redis_client.get(key)
            if email is not None:
                await redis_client.delete(key)
            return email
        if data.email and data.code:
            key = self._email_code_key(data.email.lower())
            stored = await redis_client.get(key)
            if stored is not None and hmac.compare_digest(stored, data.code):
                await redis_client.delete(key)
                return data.email.lower()
        return None

    def _sign_state(self, next_path: str) -> str:
        raw = base64.urlsafe_b64encode(next_path.encode("utf-8")).decode("ascii").rstrip("=")
        sig = self._state_sig(next_path)
        return f"{raw}.{sig}"

    def _verify_state(self, state: str) -> str | None:
        try:
            raw, sig = state.split(".", 1)
        except ValueError:
            return None
        padded = raw + "=" * (-len(raw) % 4)
        try:
            next_path = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None
        if not hmac.compare_digest(self._state_sig(next_path), sig):
            return None
        return next_path

    def _state_sig(self, value: str) -> str:
        return hmac.new(
            get_settings().secret_key.encode("utf-8"),
            value.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    @staticmethod
    def _email_code_key(email: str) -> str:
        return f"orbit:email:code:{hashlib.sha256(email.encode()).hexdigest()}"

    @staticmethod
    def _email_link_key(token: str) -> str:
        return f"orbit:email:link:{hashlib.sha256(token.encode()).hexdigest()}"

    @staticmethod
    def _pending_totp_key(user_id: uuid.UUID) -> str:
        return f"orbit:totp:pending:{user_id}"
