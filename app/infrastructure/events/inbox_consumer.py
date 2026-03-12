from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

from opentelemetry import trace

from app.infrastructure.logging import get_logger

logger = get_logger(__name__)
_tracer = trace.get_tracer(__name__)

# Registry: event_type -> handler coroutine
_handlers: dict[str, list[Callable[..., Any]]] = {}


class EventHandlerRegistry:
    """Global registry mapping event types to async handler functions."""

    @staticmethod
    def register(event_type: str, handler: Callable[..., Any]) -> None:
        _handlers.setdefault(event_type, []).append(handler)

    @staticmethod
    def get_handlers(event_type: str) -> list[Callable[..., Any]]:
        return _handlers.get(event_type, [])


class InboxEventConsumer:
    """Background asyncio task that reads from Redis Streams and processes events.

    Uses XREADGROUP with a consumer group. Successfully processed events are
    marked in the inbox. Failed events increment retry_count and are retried
    with exponential backoff (see InboxRepository).
    """

    def __init__(
        self,
        redis_consumer: Any,
        session_factory: Any,
        inbox_repo: Any,
        schema: str,
        stream_key: str,
        consumer_group: str,
        consumer_name: str,
        block_ms: int = 2000,
    ) -> None:
        self._consumer = redis_consumer
        self._session_factory = session_factory
        self._inbox_repo = inbox_repo
        self._schema = schema
        self._stream_key = stream_key
        self._group = consumer_group
        self._name = consumer_name
        self._block_ms = block_ms
        self._running = False

    async def start(self) -> None:
        self._running = True
        while self._running:
            try:
                messages = await self._consumer.consume(
                    self._stream_key, self._group, self._name, block_ms=self._block_ms
                )
                for msg in messages:
                    await self._process(msg)
            except Exception as exc:
                logger.exception("InboxEventConsumer error: %s", exc)
                await asyncio.sleep(1)

    def stop(self) -> None:
        self._running = False

    async def _process(self, msg: dict[str, Any]) -> None:
        from uuid import UUID

        event_id = UUID(msg["event_id"])
        event_type = msg["event_type"]
        payload = json.loads(msg.get("payload", "{}"))

        with _tracer.start_as_current_span(
            "inbox.process",
            attributes={"event_type": event_type, "domain": self._schema},
        ):
            async with self._session_factory() as session, session.begin():
                await self._inbox_repo.upsert(session, event_id, event_type, payload, self._schema)
                if await self._inbox_repo.is_processed(session, event_id, self._schema):
                    return  # idempotency — already handled

            handlers = EventHandlerRegistry.get_handlers(event_type)
            try:
                for handler in handlers:
                    await handler(event_id, event_type, payload)
                async with self._session_factory() as session, session.begin():
                    await self._inbox_repo.mark_processed(session, event_id, self._schema)
            except Exception as exc:
                logger.error("Handler failed for %s: %s", event_id, exc)
                async with self._session_factory() as session, session.begin():
                    await self._inbox_repo.mark_failed(session, event_id, self._schema, str(exc))
