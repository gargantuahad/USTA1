from datetime import UTC, datetime


def utcnow() -> datetime:
    """Timezone-aware current time; the database columns are `timestamptz`."""
    return datetime.now(UTC)
