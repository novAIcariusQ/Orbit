"""audit entity label

Revision ID: 5c1e9a7d3b42
Revises: 767edcd55e8b
Create Date: 2026-12-23 17:16:33.402618
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '5c1e9a7d3b42'
down_revision: str | None = '767edcd55e8b'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('audit_logs', sa.Column('entity_label', sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column('audit_logs', 'entity_label')
