from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool


def create_engine(
    database_url: str,
    *,
    debug: bool = False,
    pool_size: int = 10,
    max_overflow: int = 20,
    use_null_pool: bool = False,
) -> AsyncEngine:
    """Create an async SQLAlchemy engine.

    Args:
        database_url: Must start with postgresql+asyncpg://
        debug: If True, echo SQL statements (development only)
        pool_size: Number of connections to maintain in pool
        max_overflow: Extra connections beyond pool_size allowed
        use_null_pool: Disable pooling (for Alembic migrations)
    """
    kwargs: dict[str, Any] = dict(
        echo=debug,
        pool_pre_ping=True,
        pool_recycle=3600,
    )
    if use_null_pool:
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_size"] = pool_size
        kwargs["max_overflow"] = max_overflow

    return create_async_engine(database_url, **kwargs)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the given engine.

    expire_on_commit=False allows accessing attributes after commit
    without triggering lazy loads.
    """
    # autobegin=False: transactions are started only via UnitOfWork.__aenter__ (session.begin()).
    # Without this, SQLAlchemy auto-begins on the first query, causing
    # "A transaction is already begun" when UoW then calls session.begin() explicitly.
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autobegin=False)
