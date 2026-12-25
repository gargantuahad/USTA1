"""How to reach the database: the same address for the app (asyncpg) and Alembic (psycopg2)."""

import ssl
from typing import Any

import certifi
from sqlalchemy.engine import URL

from app.core.config import settings


def _wants_tls(url: URL) -> bool:
    """`sslmode` in DATABASE_URL, as managed hosts write it. Anything that asks for encryption also
    gets the server's certificate checked: "require" alone would accept an impostor's."""
    return url.query.get("sslmode") in ("require", "verify-ca", "verify-full")


def _bare(url: URL, driver: str) -> URL:
    # The query holds libpq options (sslmode, channel_binding) that asyncpg does not know.
    return url.set(drivername=f"postgresql+{driver}", query={})


def async_connection() -> tuple[URL, dict[str, Any]]:
    """(URL, connect_args) for create_async_engine."""
    url = settings.database_url
    args: dict[str, Any] = {}
    if _wants_tls(url):
        args["ssl"] = ssl.create_default_context(cafile=certifi.where())
    return _bare(url, "asyncpg"), args


def sync_connection() -> tuple[URL, dict[str, Any]]:
    """(URL, connect_args) for create_engine, used by migrations."""
    url = settings.database_url
    args: dict[str, Any] = {}
    if _wants_tls(url):
        args = {"sslmode": "verify-full", "sslrootcert": certifi.where()}
    return _bare(url, "psycopg2"), args
