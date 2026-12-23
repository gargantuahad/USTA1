"""Image uploads. The browser sends the file as the request body; the API checks, cleans and
stores it (app/application/media.py) and returns the URL to put in a gig, avatar or message."""

from collections.abc import Iterable

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import CurrentUser, DbSession
from app.api.rate_limit import user_rate_limit
from app.application import media as media_service
from app.application.media import MediaError
from app.core.config import settings
from app.domain.media import MediaFile
from app.schemas.media import MediaFileResponse

router = APIRouter()

IMAGE_BODY = {
    "requestBody": {
        "required": True,
        "description": "The image file itself (JPEG, PNG, WebP or GIF), not a multipart form.",
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
    }
}


async def read_limited(request: Request, limit: int) -> bytes:
    """The request body, refusing more than `limit` bytes without reading them all."""
    too_large = HTTPException(
        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        detail=f"The file is larger than {limit // (1024 * 1024)} MB",
    )
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise too_large
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise too_large
        chunks.append(chunk)
    return b"".join(chunks)


async def require_own_media(db: DbSession, user_id: int, urls: Iterable[str | None]) -> None:
    """422 if any of `urls` is an upload of someone else's (links elsewhere are not checked here)."""
    try:
        await media_service.check_owned(db, user_id, [url for url in urls if url])
    except MediaError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None


@router.post(
    "/images",
    response_model=MediaFileResponse,
    status_code=status.HTTP_201_CREATED,
    openapi_extra=IMAGE_BODY,
    dependencies=[Depends(user_rate_limit("upload", limit=60, window_seconds=3600))],
)
async def upload_image(request: Request, current_user: CurrentUser, db: DbSession) -> MediaFile:
    data = await read_limited(request, settings.UPLOAD_MAX_BYTES)
    if not data:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The file is empty")
    try:
        media = await media_service.save_image(db, current_user.id, data)
    except MediaError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    await db.commit()
    return media
