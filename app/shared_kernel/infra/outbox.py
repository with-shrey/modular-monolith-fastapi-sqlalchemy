from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.shared_kernel.domain.events import DomainEvent


class OutboxRepository:
    """Transactional outbox for reliably persisting and relaying domain events.

    Events are written to the outbox table in the same transaction as the
    aggregate mutation. A background relay worker polls and publishes to Redis.
    Uses FOR UPDATE SKIP LOCKED so concurrent workers don't double-process.
    """

    async def insert(self, session: AsyncSession, event: DomainEvent, schema: str) -> None:
        await session.execute(
            text(
                f"INSERT INTO {schema}.outbox "
                "(event_id, event_type, aggregate_id, aggregate_type, "
                " occurred_at, payload, schema_version) "
                "VALUES (:event_id, :event_type, :aggregate_id, :aggregate_type, "
                "        :occurred_at, :payload, :schema_version)"
            ),
            {
                "event_id": event.event_id,
                "event_type": event.event_type,
                "aggregate_id": event.aggregate_id,
                "aggregate_type": event.aggregate_type,
                "occurred_at": event.occurred_at,
                "payload": json.dumps(event.payload),
                "schema_version": event.schema_version,
            },
        )

    async def fetch_pending(
        self, session: AsyncSession, schema: str, limit: int = 100
    ) -> list[dict[str, Any]]:
        """Fetch un-relayed events, locking rows so concurrent workers skip them."""
        result = await session.execute(
            text(
                f"SELECT event_id, event_type, aggregate_id, aggregate_type, "
                f"       occurred_at, payload, schema_version "
                f"FROM {schema}.outbox "
                f"WHERE relayed_at IS NULL "
                f"ORDER BY occurred_at "
                f"LIMIT :limit "
                f"FOR UPDATE SKIP LOCKED"
            ),
            {"limit": limit},
        )
        return [dict(row._mapping) for row in result]

    async def mark_relayed(self, session: AsyncSession, event_id: UUID, schema: str) -> None:
        await session.execute(
            text(f"UPDATE {schema}.outbox SET relayed_at = NOW() WHERE event_id = :event_id"),
            {"event_id": event_id},
        )
