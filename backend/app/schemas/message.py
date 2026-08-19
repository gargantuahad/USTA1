from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


class MessageBase(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    attachments: List[str] = []


class MessageCreate(MessageBase):
    order_id: int
    receiver_id: int


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    order_id: int
    sender_id: int
    receiver_id: int
    content: str
    is_read: bool
    read_at: Optional[datetime] = None
    attachments: List[str] = []
    created_at: datetime
    updated_at: datetime
    sender: Optional["UserResponse"] = None


class MessageListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    order_id: int
    sender_id: int
    content: str
    is_read: bool
    created_at: datetime
    sender_name: str
    sender_avatar: Optional[str] = None


class MessageSearchFilters(BaseModel):
    order_id: Optional[int] = None
    is_read: Optional[bool] = None
    page: int = 1
    limit: int = 50


class MessageSearchResponse(BaseModel):
    items: List[MessageListItem]
    total: int
    page: int
    limit: int
    total_pages: int
    unread_count: int