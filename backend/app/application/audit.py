"""The admin audit log: who changed what, written in the same transaction as the change."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.operations import AdminAction
from app.domain.user import User


def record(
    db: AsyncSession, admin: User, action: str, target_type: str, target_id: int, **details: Any
) -> None:
    db.add(
        AdminAction(
            admin_id=admin.id, action=action, target_type=target_type, target_id=target_id, details=details
        )
    )
