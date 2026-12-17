"""Gig images table, JSON -> JSONB, GIN index on gig tags

Replaces the gigs.gallery_images JSON column with a gig_images table so that
images can be ordered, moderated and served from a CDN individually.

Revision ID: a1f3c5d7e9b2
Revises: e9c9edd26bae
Create Date: 2026-12-18 02:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a1f3c5d7e9b2"
down_revision: str | Sequence[str] | None = "e9c9edd26bae"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_COLUMNS = [
    ("profiles", "languages"),
    ("gigs", "tags"),
    ("gigs", "faq"),
    ("gig_packages", "features"),
    ("messages", "attachments"),
]


def upgrade() -> None:
    op.create_table(
        "gig_images",
        sa.Column("gig_id", sa.Integer(), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["gig_id"], ["gigs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gig_images_gig_id", "gig_images", ["gig_id"], unique=False)

    # Move existing gallery URLs into the new table, keeping their order.
    op.execute(
        """
        INSERT INTO gig_images (gig_id, url, sort_order)
        SELECT g.id, img.value, (img.ordinality - 1)::int
        FROM gigs g, json_array_elements_text(g.gallery_images) WITH ORDINALITY AS img(value, ordinality)
        """
    )
    op.drop_column("gigs", "gallery_images")

    for table, column in JSON_COLUMNS:
        op.alter_column(
            table,
            column,
            type_=postgresql.JSONB(),
            existing_type=sa.JSON(),
            existing_nullable=False,
            postgresql_using=f"{column}::jsonb",
        )
    op.create_index("ix_gigs_tags", "gigs", ["tags"], unique=False, postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("ix_gigs_tags", table_name="gigs", postgresql_using="gin")
    for table, column in JSON_COLUMNS:
        op.alter_column(
            table,
            column,
            type_=sa.JSON(),
            existing_type=postgresql.JSONB(),
            existing_nullable=False,
            postgresql_using=f"{column}::json",
        )

    op.add_column(
        "gigs",
        sa.Column("gallery_images", sa.JSON(), server_default=sa.text("'[]'::json"), nullable=False),
    )
    op.execute(
        """
        UPDATE gigs g SET gallery_images = sub.urls
        FROM (
            SELECT gig_id, json_agg(url ORDER BY sort_order) AS urls
            FROM gig_images GROUP BY gig_id
        ) sub
        WHERE sub.gig_id = g.id
        """
    )
    op.alter_column("gigs", "gallery_images", server_default=None)
    op.drop_index("ix_gig_images_gig_id", table_name="gig_images")
    op.drop_table("gig_images")
