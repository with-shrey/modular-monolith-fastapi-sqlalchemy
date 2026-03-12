from __future__ import annotations

import asyncio
import json
from typing import Any

from opentelemetry import trace

from app.infrastructure.logging import get_logger
from app.infrastructure.telemetry.metrics import events_published

logger = get_logger(__name__)
_tracer = trace.get_tracer(__name__)


class OutboxRelayWorker:
    """Background asyncio task that polls outbox tables and publishes events to Redis.

    Runs every `interval_s` seconds. For each domain schema, fetches pending
    (un-relayed) outbox events, publishes to Redis stream `{schema}:events`,
    then marks them as relayed. Uses FOR UPDATE SKIP LOCKED so multiple workers
    don't double-process.
    """

    def __init__(
        self,
        session_factory: Any,
        outbox_repo: Any,
        redis_publisher: Any,
        schemas: list[str],
        interval_s: float = 1.0,
    ) -> None:
        self._session_factory = session_factory
        self._outbox_repo = outbox_repo
        self._publisher = redis_publisher
        self._schemas = schemas
        self._interval_s = interval_s
        self._running = False

    async def start(self) -> None:
        self._running = True
        while self._running:
            try:
                await self._relay_all()
            except Exception as exc:
                logger.exception("OutboxRelayWorker error: %s", exc)
            await asyncio.sleep(self._interval_s)

    def stop(self) -> None:
        self._running = False

    async def _relay_all(self) -> None:
        for schema in self._schemas:
            await self._relay_schema(schema)

    async def _relay_schema(self, schema: str) -> None:
        with _tracer.start_as_current_span("outbox.relay", attributes={"domain": schema}):
            async with self._session_factory() as session:
                async with session.begin():
                    rows = await self._outbox_repo.fetch_pending(session, schema, limit=100)
                    for row in rows:
                        try:
                            stream_key = f"{schema}:events"
                            # Reconstruct a minimal dict for publishing
                            await self._publisher._client.xadd(
                                stream_key,
                                {
                                    "event_id": str(row["event_id"]),
                                    "event_type": row["event_type"],
                                    "aggregate_id": str(row["aggregate_id"]),
                                    "aggregate_type": row["aggregate_type"],
                                    "occurred_at": str(row["occurred_at"]),
                                    "payload": json.dumps(row["payload"]),
                                    "schema_version": str(row.get("schema_version", 1)),
                                },
                            )
                            await self._outbox_repo.mark_relayed(session, row["event_id"], schema)
                            events_published.add(
                                1, {"domain": schema, "event_type": row["event_type"]}
                            )
                        except Exception as exc:
                            logger.error("Failed to relay event %s: %s", row["event_id"], exc)
