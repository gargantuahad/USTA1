"""Counting errors in the database, so admins can see them without a log platform or Sentry."""

import hashlib
import logging
import re

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.db.session import async_session_maker
from app.domain.operations import ErrorEvent
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

# Numbers and ids differ between two occurrences of the same error; they must not split it.
_VARIABLE = re.compile(r"0x[0-9a-fA-F]+|[0-9a-fA-F-]{32,}|\d+")


async def record_error(source: str, message: str, location: str, request_id: str | None = None) -> None:
    """Count one error, in its own transaction. Never raises: reporting a problem must not cause
    another one."""
    message = " ".join(message.split())[:500] or "(no message)"
    location = location.split("?")[0][:300]  # query strings can hold tokens
    same = "|".join((source, _VARIABLE.sub("#", message), _VARIABLE.sub("#", location)))
    now = utcnow()
    values = {
        "message": message,
        "location": location,
        "last_seen_at": now,
        "release": settings.RELEASE[:64],
        "request_id": request_id[:128] if request_id else None,
    }
    try:
        async with async_session_maker() as db:
            await db.execute(
                insert(ErrorEvent)
                .values(
                    fingerprint=hashlib.sha256(same.encode()).hexdigest(),
                    source=source,
                    count=1,
                    first_seen_at=now,
                    **values,
                )
                .on_conflict_do_update(
                    index_elements=[ErrorEvent.fingerprint],
                    set_={**values, "count": func.least(ErrorEvent.count + 1, 2_000_000_000)},
                )
            )
            await db.commit()
    except Exception:
        logger.warning("Could not record an error", exc_info=True)
