from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.marketplace import Notification


def notify(
    db: AsyncSession,
    *,
    user_id: int,
    type: str,
    title: str,
    message: str,
    params: dict[str, Any] | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    action_url: str | None = None,
) -> None:
    """Queue an in-app notification in the current transaction. `title` and `message` are the
    English fallback; the site translates by `type`, filling in `params` (every type needs a text in
    frontend/src/shared/i18n/dictionaries).

    Flush first if `entity_id` comes from an object created in this transaction.
    """
    db.add(
        Notification(
            user_id=user_id,
            type=type,
            title=title,
            message=message,
            params=params or {},
            related_entity_type=entity_type,
            related_entity_id=entity_id,
            action_url=action_url,
        )
    )
