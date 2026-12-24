"""Validate the deferred access foreign keys.

Revision ID: 9101e96c6ac0
Revises: 8b7e546f9cf5
Create Date: 2026-12-24 15:10:36.087508
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "9101e96c6ac0"
down_revision: str | None = "8b7e546f9cf5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

USERS_FK = "fk_users_person_id_persons"
LINKS_FK = "fk_share_links_task_id_tasks"


def upgrade() -> None:
    # Both keys were created NOT VALID because the target tables arrived later.
    # The references are clean, so validation is instant and makes the keys
    # enforce every existing row, not only new ones.
    op.execute(f"ALTER TABLE users VALIDATE CONSTRAINT {USERS_FK}")
    op.execute(f"ALTER TABLE share_links VALIDATE CONSTRAINT {LINKS_FK}")


def downgrade() -> None:
    # Return to the deferred state: drop the validated key and re-add it NOT VALID.
    op.execute(f"ALTER TABLE users DROP CONSTRAINT {USERS_FK}")
    op.execute(
        f"ALTER TABLE users ADD CONSTRAINT {USERS_FK} "
        "FOREIGN KEY (person_id) REFERENCES persons(id) "
        "ON DELETE SET NULL NOT VALID"
    )
    op.execute(f"ALTER TABLE share_links DROP CONSTRAINT {LINKS_FK}")
    op.execute(
        f"ALTER TABLE share_links ADD CONSTRAINT {LINKS_FK} "
        "FOREIGN KEY (task_id) REFERENCES tasks(id) "
        "ON DELETE CASCADE NOT VALID"
    )
