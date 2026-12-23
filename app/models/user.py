"""Platform users: members and administrators.

Owned by DevOps/Security (authentication, access and audit).

There is no self-service registration: an account exists only after an
administrator added the GitHub login or the e-mail address to the allowlist, so
this table *is* the allowlist. Signing in fills the row in.

`person_id` points at the People card and `github_token_*` hold the user's OAuth
token: both belong to seams with other zones. The foreign key to `persons` is
added once that model lands, and the encryption scheme for the token and the TOTP
secret is decided in stage 3.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin

ROLE_MEMBER = "member"
ROLE_ADMIN = "admin"

LOGIN_MAX = 64
GITHUB_LOGIN_MAX = 39
EMAIL_MAX = 320


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('member', 'admin')", name="role_allowed"),
        CheckConstraint("locale IN ('en', 'pt')", name="locale_allowed"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # FK to persons.id arrives together with the Person model (backend developer).
    person_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)

    # Administrator sign-in at /admin/login; members have none.
    login: Mapped[str | None] = mapped_column(String(LOGIN_MAX), unique=True)
    github_login: Mapped[str | None] = mapped_column(String(GITHUB_LOGIN_MAX), unique=True)
    github_user_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    email: Mapped[str | None] = mapped_column(String(EMAIL_MAX), unique=True)

    role: Mapped[str] = mapped_column(String(16), default=ROLE_MEMBER, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    totp_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    locale: Mapped[str] = mapped_column(String(5), default="en", nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Administrator sign-in throttling: five failures lock the account for 15 minutes.
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # User-to-server OAuth token: writes are attributed to the user in GitHub.
    github_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    github_token_scopes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    github_token_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
