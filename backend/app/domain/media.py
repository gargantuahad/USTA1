from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import BaseModel


class MediaFile(BaseModel):
    """An uploaded image, already checked and re-encoded (app/application/media.py).

    Gigs, profiles and messages refer to it by URL. Only its owner may attach it; files nothing
    refers to a day after upload are deleted by the worker.
    """

    __tablename__ = "media_files"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    url: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        Index("ix_media_files_owner_id", "owner_id"),
        Index("ix_media_files_created_at", "created_at"),
    )
