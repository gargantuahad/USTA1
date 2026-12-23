"""Image uploads: check, clean, store, and tidy up.

An upload must decode as JPEG, PNG, WebP or GIF, whatever its name or Content-Type claims. It is
re-encoded as WebP, at most IMAGE_MAX_SIDE pixels on its longer side, turned upright by its EXIF
orientation and stripped of metadata: phone photos carry the GPS position where they were taken.
Re-encoding also defeats files that are an image and something else at once.
"""

import asyncio
import io
import uuid
import warnings
from dataclasses import dataclass
from datetime import timedelta

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domain.marketplace import GigImage, Message
from app.domain.media import MediaFile
from app.domain.user import Profile
from app.infrastructure.storage import get_storage
from app.utils.time import utcnow

# Only these decoders ever see an upload: every other format Pillow knows (TIFF, PSD, ...) is
# refused without being parsed, which keeps their bugs out of reach.
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP", "GIF")
# Decoded size limit. A small compressed file can expand to gigabytes (a "decompression bomb").
MAX_PIXELS = 40_000_000
# Uploaded but never attached (or no longer used) files are deleted after this long.
UNUSED_FOR = timedelta(days=1)


class MediaError(ValueError):
    pass


@dataclass(frozen=True)
class ProcessedImage:
    data: bytes
    width: int
    height: int
    content_type: str = "image/webp"


def process_image(data: bytes, max_side: int) -> ProcessedImage:
    """Decode, check and re-encode an uploaded image. Raises MediaError for anything else."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS) as source:
                if source.format not in ALLOWED_FORMATS:
                    raise MediaError("Unsupported image format: use JPEG, PNG, WebP or GIF")
                if source.width * source.height > MAX_PIXELS:
                    raise MediaError("The image has too many pixels")
                source.seek(0)  # the first frame of an animation
                image = ImageOps.exif_transpose(source)
                icc_profile = source.info.get("icc_profile")
                has_alpha = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
                image = image.convert("RGBA" if has_alpha else "RGB")
    except MediaError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise MediaError("The file is not an image, or it is too large") from exc
    except (OSError, SyntaxError, ValueError) as exc:  # truncated or corrupt data
        raise MediaError("The image could not be read") from exc
    image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    # Only the colour profile is kept (wide-gamut photos look wrong without it); no EXIF or XMP.
    image.save(out, "WEBP", quality=82, method=4, exif=b"", xmp=b"", icc_profile=icc_profile or b"")
    return ProcessedImage(out.getvalue(), image.width, image.height)


async def save_image(db: AsyncSession, owner_id: int, data: bytes) -> MediaFile:
    processed = await asyncio.to_thread(process_image, data, settings.IMAGE_MAX_SIDE)
    key = f"images/{uuid.uuid4().hex}.webp"
    await get_storage().put(key, processed.data, processed.content_type)
    media = MediaFile(
        owner_id=owner_id,
        key=key,
        url=f"{settings.media_base_url}/{key}",
        content_type=processed.content_type,
        size_bytes=len(processed.data),
        width=processed.width,
        height=processed.height,
    )
    db.add(media)
    await db.flush()
    return media


def is_uploaded(url: str) -> bool:
    return url.startswith(f"{settings.media_base_url}/")


async def check_owned(db: AsyncSession, owner_id: int, urls: list[str]) -> None:
    """Uploaded files may only be attached by the person who uploaded them. Links elsewhere are
    checked by the URL validator (MEDIA_ALLOWED_HOSTS) instead."""
    ours = {url for url in urls if is_uploaded(url)}
    if not ours:
        return
    query = select(MediaFile.url).where(MediaFile.url.in_(ours), MediaFile.owner_id == owner_id)
    found = await db.scalars(query)
    if ours - set(found):
        raise MediaError("Unknown image: upload it first")


async def delete_unused(db: AsyncSession, limit: int = 200) -> int:
    """Delete files uploaded over a day ago that no gig, profile or message refers to."""
    referenced = or_(
        exists().where(GigImage.url == MediaFile.url),
        exists().where(Profile.avatar_url == MediaFile.url),
        exists().where(Message.attachments.op("@>")(func.jsonb_build_array(MediaFile.url))),
    )
    unused = await db.scalars(
        select(MediaFile)
        .where(MediaFile.created_at < utcnow() - UNUSED_FOR, ~referenced)
        .order_by(MediaFile.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    storage = get_storage()
    count = 0
    for media in unused:
        await storage.delete(media.key)
        await db.delete(media)
        count += 1
    return count
