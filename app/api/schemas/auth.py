"""Sign-in, the current session and the administrator's own credentials."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import EmailStr, Field, model_validator

from app.api.schemas.common import ApiInput, ApiModel

Locale = Literal["en", "pt"]
Role = Literal["member", "admin"]


class SessionUser(ApiModel):
    id: uuid.UUID
    name: str
    role: Role
    locale: Locale
    github_login: str | None = None
    email: str | None = None
    person_id: uuid.UUID | None = None
    avatar_url: str | None = None
    has_password: bool = Field(False, description="The account can use /admin/login")
    totp_enabled: bool = False


class Session(ApiModel):
    user: SessionUser | None = Field(description="Null for a guest")


class SessionUpdate(ApiInput):
    locale: Locale


class EmailCodeRequest(ApiInput):
    email: EmailStr


class EmailVerify(ApiInput):
    """Either the 6-digit code with the address, or the token from the mailed link."""

    email: EmailStr | None = None
    code: str | None = Field(None, pattern=r"^\d{6}$")
    token: str | None = Field(None, min_length=20, max_length=200)

    @model_validator(mode="after")
    def one_way_to_verify(self) -> EmailVerify:
        if self.token is None and (self.email is None or self.code is None):
            raise ValueError("send either token, or email together with code")
        return self


class AdminLogin(ApiInput):
    login: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=200)
    totp_code: str | None = Field(None, pattern=r"^\d{6}$")


class PasswordChange(ApiInput):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=12, max_length=200)


class TotpSetup(ApiModel):
    secret: str = Field(description="Base32 secret for manual entry")
    otpauth_uri: str = Field(description="otpauth:// address; the browser draws the QR code")


class TotpConfirm(ApiInput):
    code: str = Field(pattern=r"^\d{6}$")


class TotpDisable(ApiInput):
    password: str = Field(min_length=1, max_length=200)
