from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings
from app.db.connection import async_connection


class Base(DeclarativeBase):
    pass


_url, _connect_args = async_connection()
engine = create_async_engine(
    _url,
    echo=settings.DEBUG,
    pool_pre_ping=True,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_timeout=settings.DB_POOL_TIMEOUT,
    # Postgres's default random_page_cost (4) assumes spinning disks. With it, the planner reads
    # every gig rather than use the search indexes whenever a word is common. 1.1 is the usual
    # value for SSDs, which any server this runs on has. Harmless if the server already sets it.
    connect_args={**_connect_args, "server_settings": {"random_page_cost": "1.1"}},
)

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, rolled back if the request fails.

    The schema is managed only by Alembic (`alembic upgrade head`); the app never creates tables.
    """
    async with async_session_maker() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
