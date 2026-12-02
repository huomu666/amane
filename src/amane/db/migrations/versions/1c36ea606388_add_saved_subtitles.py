"""add saved subtitles

Revision ID: 1c36ea606388
Revises: e23ae9ca4a36
Create Date: 2026-12-02 09:08:48.310669
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1c36ea606388"
down_revision: str | None = "e23ae9ca4a36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "subtitles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("metadata_id", sa.Integer(), sa.ForeignKey("metadata.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("language", sa.String()),
        sa.Column("format", sa.String(), nullable=False),
        sa.Column("duration_seconds", sa.Float()),
        sa.Column("cd", sa.Integer()),
        sa.Column("original_locator", sa.String(), nullable=False),
        sa.Column("normalized_locator", sa.String(), nullable=False),
        sa.Column("deleted", sa.Boolean(), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.UniqueConstraint("metadata_id", "source", "key"),
    )
    op.create_index("ix_subtitles_metadata_id", "subtitles", ["metadata_id"])
    op.create_table(
        "subtitle_media",
        sa.Column("subtitle_id", sa.Integer(), sa.ForeignKey("subtitles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("media_file_id", sa.Integer(), sa.ForeignKey("media_files.id", ondelete="CASCADE"), primary_key=True),
    )


def downgrade() -> None:
    op.drop_table("subtitle_media")
    op.drop_index("ix_subtitles_metadata_id", "subtitles")
    op.drop_table("subtitles")
