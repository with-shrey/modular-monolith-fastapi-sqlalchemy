from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession

# Exponential backoff delays in seconds; index = retry_count
_RETRY_DELAYS = [5, 30, 120, 600, 3600]  # 5s, 30s, 2m, 10m, 1h
_MAX_RETRIES = len(_RETRY_DELAYS)  # 5 retries then dead (retry_count becomes 6)


def _next_retry_at(retry_count: int) -> datetime | None:
    """Return the next retry timestamp for a given retry count.

    Returns None when retry_count reaches _MAX_RETRIES (event becomes dead).
    """
    if retry_count >= _MAX_RETRIES:
        return None
    delay = _RETRY_DELAYS[retry_count]
    return datetime.now(tz=UTC) + timedelta(seconds=delay)


class InboxRepository:
    """Idempotent inbox for tracking received domain events and their processing state.

    Duplicate event_ids are silently ignored (ON CONFLICT DO NOTHING).
    Failed events are retried with exponential backoff until retry_count = 6 (dead).
    """

    async def upsert(
        self,
        session: AsyncSession,
        event_id: UUID,
        event_type: str,
        payload: dict[str, Any],
        schema: str,
    ) -> None:
        """Insert event if not already present. Duplicate event_ids are silently ignored."""
        await session.execute(
            text(
                f"INSERT INTO {schema}.inbox (event_id, event_type, payload) "
                "VALUES (:event_id, :event_type, :payload::jsonb) "
                "ON CONFLICT (event_id) DO NOTHING"
            ),
            {
                "event_id": event_id,
                "event_type": event_type,
                "payload": json.dumps(payload),
            },
        )

    async def is_processed(self, session: AsyncSession, event_id: UUID, schema: str) -> bool:
        result = await session.execute(
            text(
                f"SELECT processed_at IS NOT NULL AS done "
                f"FROM {schema}.inbox WHERE event_id = :event_id"
            ),
            {"event_id": event_id},
        )
        row = result.fetchone()
        return bool(row.done) if row else False

    async def mark_processed(self, session: AsyncSession, event_id: UUID, schema: str) -> None:
        await session.execute(
            text(
                f"UPDATE {schema}.inbox "
                "SET processed_at = NOW(), retry_count = 0 "
                "WHERE event_id = :event_id"
            ),
            {"event_id": event_id},
        )

    async def mark_failed(
        self,
        session: AsyncSession,
        event_id: UUID,
        schema: str,
        error: str = "",
    ) -> None:
        """Increment retry count and schedule next retry with exponential backoff."""
        result = await session.execute(
            text(f"SELECT retry_count FROM {schema}.inbox WHERE event_id = :event_id"),
            {"event_id": event_id},
        )
        row = result.fetchone()
        if row is None:
            return
        new_retry_count = row.retry_count + 1
        next_retry = _next_retry_at(new_retry_count)
        await session.execute(
            text(
                f"UPDATE {schema}.inbox "
                "SET retry_count = :retry_count, "
                "    next_retry_at = :next_retry_at, "
                "    last_error = :error "
                "WHERE event_id = :event_id"
            ),
            {
                "retry_count": new_retry_count,
                "next_retry_at": next_retry,
                "error": error,
                "event_id": event_id,
            },
        )

    async def fetch_failed_for_retry(
        self, session: AsyncSession, schema: str, limit: int = 100
    ) -> list[dict[str, Any]]:
        """Return events that failed but are due for another retry attempt."""
        result = await session.execute(
            text(
                f"SELECT event_id, event_type, payload, retry_count "
                f"FROM {schema}.inbox "
                f"WHERE processed_at IS NULL "
                f"  AND retry_count < :max_retries "
                f"  AND (next_retry_at IS NULL OR next_retry_at <= NOW()) "
                f"ORDER BY next_retry_at NULLS FIRST "
                f"LIMIT :limit "
                f"FOR UPDATE SKIP LOCKED"
            ),
            {"max_retries": _MAX_RETRIES, "limit": limit},
        )
        return [dict(row._mapping) for row in result]
