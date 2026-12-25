from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import MediaUrl, Page, PageParams


class MessageCreate(BaseModel):
    order_id: int
    receiver_id: int
    content: str = Field(..., min_length=1, max_length=10000)
    attachments: list[MediaUrl] = Field(default=[], max_length=10)


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    sender_id: int
    receiver_id: int
    content: str
    is_read: bool
    read_at: datetime | None = None
    attachments: list[str] = []
    kind: str = Field("text", description="text, delivery or revision")
    contacts_hidden: bool = Field(False, description="Contact details were cut out of the text")
    created_at: datetime
    updated_at: datetime


class MessageListItem(BaseModel):
    id: int
    order_id: int
    sender_id: int
    receiver_id: int
    content: str
    is_read: bool
    created_at: datetime
    sender_name: str
    sender_avatar: str | None = None


class MessageSearchFilters(PageParams):
    order_id: int | None = None
    is_read: bool | None = None


class MessageSearchResponse(Page[MessageListItem]):
    unread_count: int
