"""photo content analysis: photos.caption/content_indexed_at/captioned_at, spaces.photo_caption_opt_in, chat_turns.ref_photos_json

Revision ID: 9d4b7e1f2a33
Revises: 7a1e4c2d9b10
Create Date: 2026-12-12 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision: str = "9d4b7e1f2a33"
down_revision: str | None = "7a1e4c2d9b10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("photos", sa.Column("caption", sa.Text(), nullable=True))  # 🔒 AES-GCM
    op.add_column(
        "photos",
        sa.Column(
            "content_indexed_at", sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql"), nullable=True
        ),
    )
    op.add_column(
        "photos",
        sa.Column("captioned_at", sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql"), nullable=True),
    )
    op.add_column(
        "memory_spaces",
        sa.Column("photo_caption_opt_in", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("chat_turns", sa.Column("ref_photos_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_turns", "ref_photos_json")
    op.drop_column("memory_spaces", "photo_caption_opt_in")
    op.drop_column("photos", "captioned_at")
    op.drop_column("photos", "content_indexed_at")
    op.drop_column("photos", "caption")
