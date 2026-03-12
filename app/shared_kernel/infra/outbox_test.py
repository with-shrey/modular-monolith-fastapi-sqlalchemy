"""Integration tests for OutboxRepository using testcontainers[postgres]."""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Generator

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from uuid import uuid4

import pytest
from sqlalchemy import text

from app.shared_kernel.domain.events import DomainEvent
from app.shared_kernel.infra.outbox import OutboxRepository

SCHEMA = "test"

DDL = f"""
CREATE SCHEMA IF NOT EXISTS {SCHEMA};
CREATE TABLE IF NOT EXISTS {SCHEMA}.outbox (
    event_id       UUID PRIMARY KEY,
    event_type     TEXT NOT NULL,
    aggregate_id   UUID NOT NULL,
    aggregate_type TEXT NOT NULL,
    occurred_at    TIMESTAMPTZ NOT NULL,
    relayed_at     TIMESTAMPTZ,
    payload        JSONB NOT NULL DEFAULT '{{}}',
    schema_version INT  NOT NULL DEFAULT 1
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


def _event(**kw: Any) -> DomainEvent:
    return DomainEvent(
        event_type=kw.get("event_type", "test.happened"),
        aggregate_id=kw.get("aggregate_id", uuid4()),
        aggregate_type="TestAggregate",
        payload=kw.get("payload", {}),
    )


async def test_insert_and_fetch_pending(session: Any) -> None:
    repo = OutboxRepository()
    event = _event()
    await repo.insert(session, event, SCHEMA)
    await session.flush()
    rows = await repo.fetch_pending(session, SCHEMA)
    ids = [r["event_id"] for r in rows]
    assert event.event_id in ids


async def test_mark_relayed_excludes_from_pending(session: Any) -> None:
    repo = OutboxRepository()
    event = _event()
    await repo.insert(session, event, SCHEMA)
    await session.flush()
    await repo.mark_relayed(session, event.event_id, SCHEMA)
    await session.flush()
    rows = await repo.fetch_pending(session, SCHEMA)
    ids = [r["event_id"] for r in rows]
    assert event.event_id not in ids


async def test_payload_stored_as_jsonb(session: Any) -> None:
    repo = OutboxRepository()
    event = _event(payload={"amount": 42, "currency": "USD"})
    await repo.insert(session, event, SCHEMA)
    await session.flush()
    rows = await repo.fetch_pending(session, SCHEMA)
    row = next(r for r in rows if r["event_id"] == event.event_id)
    assert row["payload"]["amount"] == 42
