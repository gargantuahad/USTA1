"""Image uploads: only real images are kept, cleaned of metadata, sized down, owned, tidied up."""

import io
import struct
import zlib
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from botocore.stub import Stubber
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import media as media_service
from app.application.media import MediaError, process_image
from app.core.config import settings
from app.domain.marketplace import Category
from app.domain.media import MediaFile
from app.domain.user import UserRole
from app.infrastructure.storage import S3Storage
from app.utils.time import utcnow
from tests.conftest import GIG_PAYLOAD, auth_headers, create_user

API = settings.API_V1_STR
GPS = 0x8825
ORIENTATION = 0x0112


def jpeg_with_location(width: int = 3000, height: int = 2000) -> bytes:
    image = Image.new("RGB", (width, height), (200, 30, 30))
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # the camera was turned: display rotated by 90 degrees
    exif[GPS] = {2: (42.0, 52.0, 12.0), 4: (74.0, 35.0, 24.0)}  # Bishkek
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()


def png(width: int = 64, height: int = 48) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (width, height), (0, 120, 255, 128)).save(out, "PNG")
    return out.getvalue()


def png_header_claiming(width: int, height: int) -> bytes:
    """A tiny file whose header claims a huge image: decoding it would need gigabytes."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(b"\0" * 100))
        + chunk(b"IEND", b"")
    )


def test_photos_lose_their_location_are_turned_upright_and_sized_down() -> None:
    result = process_image(jpeg_with_location(), max_side=1600)
    image = Image.open(io.BytesIO(result.data))
    assert image.format == "WEBP"
    assert (image.width, image.height) == (result.width, result.height) == (1067, 1600)  # rotated
    assert not image.getexif()
    assert b"Exif" not in result.data and b"GPS" not in result.data


def test_transparency_is_kept() -> None:
    image = Image.open(io.BytesIO(process_image(png(), max_side=1600).data))
    assert image.mode == "RGBA"
    assert image.size == (64, 48)  # small images are not enlarged


@pytest.mark.parametrize(
    "data",
    [
        b"just some text",
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        b"GIF89a<script>alert(1)</script>",
        png()[:60],  # cut short
        b"II*\x00\x08\x00\x00\x00" + b"\x00" * 64,  # TIFF: a format Pillow knows but we do not take
    ],
    ids=["text", "svg", "fake-gif", "truncated", "tiff"],
)
def test_anything_but_an_image_is_refused(data: bytes) -> None:
    with pytest.raises(MediaError):
        process_image(data, max_side=1600)


def test_decompression_bombs_are_refused_before_decoding() -> None:
    with pytest.raises(MediaError):
        process_image(png_header_claiming(20_000, 20_000), max_side=1600)


async def upload(client: AsyncClient, headers: dict[str, str], data: bytes) -> Any:
    return await client.post(
        f"{API}/media/images", content=data, headers={**headers, "Content-Type": "application/octet-stream"}
    )


async def set_avatar(client: AsyncClient, headers: dict[str, str], url: str) -> int:
    response = await client.patch(f"{API}/users/me/profile", json={"avatar_url": url}, headers=headers)
    return response.status_code


async def test_upload_and_serve(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "seller@example.com", role=UserRole.SELLER)
    headers = await auth_headers(client, "seller@example.com")
    response = await upload(client, headers, jpeg_with_location(800, 600))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["url"].startswith(f"{settings.media_base_url}/images/") and body["url"].endswith(".webp")
    assert (body["width"], body["height"]) == (600, 800)

    served = await client.get(body["url"].removeprefix(settings.FRONTEND_URL))
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/webp"
    assert "immutable" in served.headers["cache-control"]
    assert served.headers["x-content-type-options"] == "nosniff"


async def test_uploads_need_a_signed_in_user_and_a_real_image(client: AsyncClient, db: AsyncSession) -> None:
    assert (await upload(client, {}, png())).status_code == 401
    await create_user(db, "buyer@example.com")
    headers = await auth_headers(client, "buyer@example.com")
    assert (await upload(client, headers, b"<html>not an image</html>")).status_code == 422
    assert (await upload(client, headers, b"")).status_code == 422


async def test_oversized_uploads_are_refused(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "UPLOAD_MAX_BYTES", 2048)
    await create_user(db, "buyer@example.com")
    headers = await auth_headers(client, "buyer@example.com")
    response = await upload(client, headers, jpeg_with_location(1200, 900))
    assert response.status_code == 413


async def test_only_the_uploader_can_attach_an_upload(client: AsyncClient, db: AsyncSession) -> None:
    category = Category(name="Design", slug="design")
    db.add(category)
    await db.commit()
    await create_user(db, "owner@example.com", role=UserRole.SELLER)
    await create_user(db, "other@example.com", role=UserRole.SELLER)
    owner = await auth_headers(client, "owner@example.com")
    other = await auth_headers(client, "other@example.com")
    url = (await upload(client, owner, png())).json()["url"]
    gig = {**GIG_PAYLOAD, "category_id": category.id, "images": [url]}

    stolen = await client.post(f"{API}/gigs", json=gig, headers=other)
    assert stolen.status_code == 422
    assert (
        await client.patch(f"{API}/users/me/profile", json={"avatar_url": url}, headers=other)
    ).status_code == 422

    created = await client.post(f"{API}/gigs", json=gig, headers=owner)
    assert created.status_code == 201, created.text
    assert created.json()["images"][0]["url"] == url
    made_up = f"{settings.media_base_url}/images/{'0' * 32}.webp"
    assert (
        await client.patch(f"{API}/users/me/profile", json={"avatar_url": made_up}, headers=owner)
    ).status_code == 422


async def test_unused_uploads_are_deleted_after_a_day(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "user@example.com")
    headers = await auth_headers(client, "user@example.com")
    kept = (await upload(client, headers, png())).json()["url"]
    dropped = (await upload(client, headers, png())).json()["url"]
    fresh = (await upload(client, headers, png())).json()["url"]
    assert (
        await client.patch(f"{API}/users/me/profile", json={"avatar_url": kept}, headers=headers)
    ).status_code == 200
    await db.execute(
        update(MediaFile).where(MediaFile.url != fresh).values(created_at=utcnow() - timedelta(days=2))
    )
    await db.commit()

    assert await media_service.delete_unused(db) == 1
    await db.commit()
    remaining = set(await db.scalars(select(MediaFile.url)))
    assert remaining == {kept, fresh}
    files = {p.name for p in Path(settings.MEDIA_DIR, "images").iterdir()}  # noqa: ASYNC240
    assert dropped.rsplit("/", 1)[1] not in files
    assert kept.rsplit("/", 1)[1] in files


async def test_s3_storage_stores_cacheable_files() -> None:
    import boto3

    client = boto3.client(
        "s3", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test"
    )
    storage = S3Storage("usta-media", None, None, client=client)
    with Stubber(client) as stub:
        stub.add_response(
            "put_object",
            {},
            {
                "Bucket": "usta-media",
                "Key": "images/a.webp",
                "Body": b"data",
                "ContentType": "image/webp",
                "CacheControl": "public, max-age=31536000, immutable",
            },
        )
        stub.add_response("delete_object", {}, {"Bucket": "usta-media", "Key": "images/a.webp"})
        await storage.put("images/a.webp", b"data", "image/webp")
        await storage.delete("images/a.webp")
        stub.assert_no_pending_responses()


def test_local_storage_stays_inside_its_directory(tmp_path: Path) -> None:
    from app.infrastructure.storage import LocalStorage

    with pytest.raises(ValueError):
        LocalStorage(str(tmp_path))._path("../outside.webp")
