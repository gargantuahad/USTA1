from typing import Annotated, Any, Generic, Literal, Self, TypeVar
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.core.config import settings

T = TypeVar("T")

# The languages of the site (frontend/src/shared/i18n/config.ts).
Language = Literal["ru", "ky", "en"]


def _check_media_url(url: str) -> str:
    """Only https links to allowed hosts. Blocks javascript:, data:, plain http and lookalikes.
    Our own uploads (settings.media_base_url) are always allowed; who may attach them is checked
    by the endpoints (app/api/v1/endpoints/media.py)."""
    if url.startswith(f"{settings.media_base_url}/") and "/../" not in url:
        return url
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    local = not settings.is_deployed and parts.scheme == "http" and host in ("localhost", "127.0.0.1")
    if parts.scheme != "https" and not local:
        raise ValueError("must be an https URL")
    if not host or parts.username or parts.password:
        raise ValueError("must be a plain https URL with a host name")
    allowed = settings.MEDIA_ALLOWED_HOSTS
    if allowed and not local and not any(host == h or host.endswith(f".{h}") for h in allowed):
        raise ValueError("this host is not allowed for media")
    return url


MediaUrl = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500), AfterValidator(_check_media_url)
]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=50)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1)
    limit: int = Field(default=settings.DEFAULT_LIMIT, ge=1, le=settings.MAX_LIMIT)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.limit


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    limit: int
    total_pages: int

    @classmethod
    def build(cls, items: list[T], total: int, params: PageParams, **extra: Any) -> Self:
        return cls(
            items=items,
            total=total,
            page=params.page,
            limit=params.limit,
            total_pages=(total + params.limit - 1) // params.limit,
            **extra,
        )
