from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.schemas.common import Page, PageParams


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    title: str
    message: str
    params: dict[str, Any] = {}
    is_read: bool
    read_at: datetime | None = None
    related_entity_type: str | None = None
    related_entity_id: int | None = None
    action_url: str | None = None
    created_at: datetime


class NotificationFilters(PageParams):
    unread_only: bool = False


class NotificationPage(Page[NotificationResponse]):
    unread_count: int


class MarkedRead(BaseModel):
    marked_read: int
