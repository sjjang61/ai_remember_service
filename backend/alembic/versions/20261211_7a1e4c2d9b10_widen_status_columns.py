"""widen status columns (needs_mapping, awaiting_owner 가 String(12)를 넘는다)

Revision ID: 7a1e4c2d9b10
Revises: 3c32109a7298
Create Date: 2026-12-11 13:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "7a1e4c2d9b10"
down_revision: str | None = "3c32109a7298"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("uploads", "deletion_requests")


def upgrade() -> None:
    for table in TABLES:
        op.alter_column(
            table, "status", existing_type=sa.String(12), type_=sa.String(20), existing_nullable=False
        )


def downgrade() -> None:
    for table in TABLES:
        op.alter_column(
            table, "status", existing_type=sa.String(20), type_=sa.String(12), existing_nullable=False
        )
