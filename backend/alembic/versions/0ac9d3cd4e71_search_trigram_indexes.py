"""search: trigram indexes on gig title and description

Revision ID: 0ac9d3cd4e71
Revises: 66bcd487c667
Create Date: 2026-12-24 12:00:00

Search filters with ILIKE '%word%', which a b-tree cannot answer: without these every search
reads every gig. pg_trgm is a trusted extension, so the database owner can enable it without
superuser rights. On a large table, build the indexes CONCURRENTLY by hand before deploying,
then this migration finds them in place.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0ac9d3cd4e71"
down_revision: str | Sequence[str] | None = "66bcd487c667"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE INDEX IF NOT EXISTS ix_gigs_title_trgm ON gigs USING gin (title gin_trgm_ops)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_gigs_description_trgm ON gigs USING gin (description gin_trgm_ops)"
    )


def downgrade() -> None:
    # The extension stays: it may have been there before, and other objects may use it.
    op.drop_index("ix_gigs_description_trgm", table_name="gigs")
    op.drop_index("ix_gigs_title_trgm", table_name="gigs")
