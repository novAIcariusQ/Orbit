"""admin login

Revision ID: 767edcd55e8b
Revises: 741ff6d0fd5b
Create Date: 2026-12-23 16:04:39.778106
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '767edcd55e8b'
down_revision: str | None = '741ff6d0fd5b'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('users', sa.Column('login', sa.String(length=64), nullable=True))
    op.create_unique_constraint(op.f('uq_users_login'), 'users', ['login'])


def downgrade() -> None:
    op.drop_constraint(op.f('uq_users_login'), 'users', type_='unique')
    op.drop_column('users', 'login')
