"""Where uploaded files are kept: a local directory, an S3-compatible bucket or a Vercel Blob store
(MEDIA_STORAGE)."""

import asyncio
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlencode

from app.core.config import settings

# Keys contain a random id, so a file never changes once written and may be cached for good.
CACHE_CONTROL = "public, max-age=31536000, immutable"


class Storage(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...

    async def delete(self, key: str) -> None: ...


class LocalStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError(f"media key outside the media directory: {key!r}")
        return path

    def _write(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(path.suffix + ".part")
        partial.write_bytes(data)
        os.replace(partial, path)  # readers never see half a file

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        await asyncio.to_thread(self._write, key, data)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)


class S3Storage:
    def __init__(self, bucket: str, endpoint_url: str | None, region: str | None, client: Any = None) -> None:
        if client is None:
            import boto3

            client = boto3.client("s3", endpoint_url=endpoint_url, region_name=region)
        self.client = client
        self.bucket = bucket

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        await asyncio.to_thread(
            self.client.put_object,
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            CacheControl=CACHE_CONTROL,
        )

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=key)


class VercelBlobStorage:
    """A public Vercel Blob store, through its HTTP API (the one Vercel's own SDKs call; their
    Python SDK would add a second HTTP stack for two requests)."""

    API = "https://vercel.com/api/blob"

    def __init__(self, token: str, public_url: str, pool: Any = None) -> None:
        if pool is None:
            import urllib3

            pool = urllib3.PoolManager(
                timeout=urllib3.Timeout(connect=5, read=20),
                # Safe to repeat: keys are random, and writing or deleting one twice changes nothing.
                retries=urllib3.Retry(total=2, backoff_factor=0.3, status_forcelist=(502, 503, 504)),
            )
        self.pool = pool
        self.token = token
        self.public_url = public_url.rstrip("/")

    def _request(self, method: str, url: str, body: bytes, headers: dict[str, str]) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.token}", "x-api-version": "12", **headers}
        response = self.pool.request(method, url, body=body, headers=headers)
        if response.status != 200:
            raise RuntimeError(f"Vercel Blob answered {response.status}: {response.data[:300]!r}")
        result = json.loads(response.data or b"null")
        return result if isinstance(result, dict) else {}

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        stored = await asyncio.to_thread(
            self._request,
            "PUT",
            f"{self.API}?{urlencode({'pathname': key})}",
            data,
            {
                "x-vercel-blob-access": "public",
                "x-add-random-suffix": "0",
                "x-allow-overwrite": "1",
                "x-content-type": content_type,
                "x-cache-control-max-age": "31536000",
            },
        )
        # A wrong MEDIA_PUBLIC_URL would save broken image links into gigs: fail the upload instead.
        if stored.get("url") != f"{self.public_url}/{key}":
            raise RuntimeError(f"MEDIA_PUBLIC_URL does not match the store: got {stored.get('url')}")

    async def delete(self, key: str) -> None:
        body = json.dumps({"urls": [f"{self.public_url}/{key}"]}).encode()
        await asyncio.to_thread(
            self._request, "POST", f"{self.API}/delete", body, {"Content-Type": "application/json"}
        )


@lru_cache
def get_storage() -> Storage:
    if settings.MEDIA_STORAGE == "s3":
        assert settings.S3_BUCKET, "MEDIA_STORAGE=s3 needs S3_BUCKET"
        return S3Storage(settings.S3_BUCKET, settings.S3_ENDPOINT_URL, settings.S3_REGION)
    if settings.MEDIA_STORAGE == "vercel_blob":
        return VercelBlobStorage(settings.BLOB_READ_WRITE_TOKEN, settings.media_base_url)
    return LocalStorage(settings.MEDIA_DIR)
