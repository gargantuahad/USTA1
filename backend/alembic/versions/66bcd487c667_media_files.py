"""media files: uploaded images

Revision ID: 66bcd487c667
Revises: c3e5f7a9b1d2
Create Date: 2026-12-24 01:26:56.531590

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "66bcd487c667"
down_revision: str | Sequence[str] | None = "c3e5f7a9b1d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "media_files",
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=200), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("content_type", sa.String(length=50), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
        sa.UniqueConstraint("url"),
    )
    op.create_index("ix_media_files_created_at", "media_files", ["created_at"], unique=False)
    op.create_index("ix_media_files_owner_id", "media_files", ["owner_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema. Files already in storage stay there."""
    op.drop_index("ix_media_files_owner_id", table_name="media_files")
    op.drop_index("ix_media_files_created_at", table_name="media_files")
    op.drop_table("media_files")
