"""Integration tests for InboxRepository using testcontainers[postgres]."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import uuid4

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Generator

import pytest
from sqlalchemy import text

from app.shared_kernel.infra.inbox import _MAX_RETRIES, InboxRepository

SCHEMA = "test_inbox"

DDL = f"""
CREATE SCHEMA IF NOT EXISTS {SCHEMA};
CREATE TABLE IF NOT EXISTS {SCHEMA}.inbox (
    event_id      UUID PRIMARY KEY,
    event_type    TEXT NOT NULL,
    payload       JSONB NOT NULL DEFAULT '{{}}',
    received_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at  TIMESTAMPTZ,
    retry_count   INT NOT NULL DEFAULT 0,
    next_retry_at TIMESTAMPTZ,
    last_error    TEXT
);
"""

pytestmark = pytest.mark.skipif(
    __import__("subprocess").run(["docker", "info"], capture_output=True, timeout=5).returncode
    != 0,
    reason="Docker not available",
)


@pytest.fixture(scope="module")
def pg_url() -> Generator[str, None, None]:
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine") as pg:
        yield pg.get_connection_url().replace("psycopg2", "asyncpg")


@pytest.fixture(scope="module")
def engine(pg_url: str) -> Any:
    from app.shared_kernel.infra.db import create_engine

    return create_engine(pg_url)


@pytest.fixture(scope="module", autouse=True)
async def setup_schema(engine: Any) -> None:
    async with engine.begin() as conn:
        await conn.execute(text(DDL))


@pytest.fixture
async def session(engine: Any) -> AsyncGenerator[Any, None]:
    from app.shared_kernel.infra.db import create_session_factory

    factory = create_session_factory(engine)
    async with factory() as s:
        yield s
        await s.rollback()


async def test_upsert_inserts_event(session: Any) -> None:
    repo = InboxRepository()
    eid = uuid4()
    await repo.upsert(session, eid, "test.event", {}, SCHEMA)
    await session.flush()
    assert not await repo.is_processed(session, eid, SCHEMA)


async def test_upsert_idempotent(session: Any) -> None:
    repo = InboxRepository()
    eid = uuid4()
    await repo.upsert(session, eid, "test.event", {"x": 1}, SCHEMA)
    await repo.upsert(session, eid, "test.event", {"x": 2}, SCHEMA)
    await session.flush()
    result = await session.execute(
        text(f"SELECT COUNT(*) FROM {SCHEMA}.inbox WHERE event_id = :eid"),
        {"eid": eid},
    )
    assert result.scalar() == 1


async def test_mark_processed(session: Any) -> None:
    repo = InboxRepository()
    eid = uuid4()
    await repo.upsert(session, eid, "test.event", {}, SCHEMA)
    await session.flush()
    assert not await repo.is_processed(session, eid, SCHEMA)
    await repo.mark_processed(session, eid, SCHEMA)
    await session.flush()
    assert await repo.is_processed(session, eid, SCHEMA)


async def test_mark_failed_increments_retry(session: Any) -> None:
    repo = InboxRepository()
    eid = uuid4()
    await repo.upsert(session, eid, "test.event", {}, SCHEMA)
    await session.flush()
    await repo.mark_failed(session, eid, SCHEMA, "some error")
    await session.flush()
    result = await session.execute(
        text(f"SELECT retry_count FROM {SCHEMA}.inbox WHERE event_id = :eid"),
        {"eid": eid},
    )
    assert result.scalar() == 1


async def test_dead_events_not_retried(session: Any) -> None:
    repo = InboxRepository()
    eid = uuid4()
    await repo.upsert(session, eid, "test.event", {}, SCHEMA)
    await session.flush()
    for _ in range(_MAX_RETRIES + 1):
        await repo.mark_failed(session, eid, SCHEMA)
    await session.flush()
    rows = await repo.fetch_failed_for_retry(session, SCHEMA)
    ids = [r["event_id"] for r in rows]
    assert eid not in ids
