"""chat_sessions.title / title_turn_id — 지난 대화 목록의 요약 제목

Revision ID: b2c8e5a7d140
Revises: 9d4b7e1f2a33
Create Date: 2026-12-12 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b2c8e5a7d140"
down_revision: str | None = "9d4b7e1f2a33"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("chat_sessions", sa.Column("title", sa.Text(), nullable=True))  # 🔒 AES-GCM
    op.add_column("chat_sessions", sa.Column("title_turn_id", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_sessions", "title_turn_id")
    op.drop_column("chat_sessions", "title")
