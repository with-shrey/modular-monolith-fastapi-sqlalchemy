from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import redis.asyncio as aioredis

if TYPE_CHECKING:
    from redis.asyncio import Redis

    from app.shared_kernel.domain.events import DomainEvent


def create_redis_client(redis_url: str) -> Redis:
    """Create an async Redis client from a URL."""
    return aioredis.from_url(redis_url, decode_responses=True)


class RedisEventPublisher:
    """Publish domain events to Redis Streams via XADD."""

    def __init__(self, client: Redis) -> None:
        self._client = client

    async def publish(self, stream_key: str, event: DomainEvent) -> str:
        """Append event to a Redis stream. Returns the stream entry ID."""
        fields: dict[str, str] = {
            "event_id": str(event.event_id),
            "event_type": event.event_type,
            "aggregate_id": str(event.aggregate_id),
            "aggregate_type": event.aggregate_type,
            "occurred_at": event.occurred_at.isoformat(),
            "payload": json.dumps(event.payload),
            "schema_version": str(event.schema_version),
        }
        result: str = await self._client.xadd(stream_key, fields)  # type: ignore[arg-type]
        return result


class RedisEventConsumer:
    """Consume domain events from Redis Streams via XREADGROUP.

    Auto-creates the consumer group if it does not exist.
    """

    def __init__(self, client: Redis) -> None:
        self._client = client

    async def _ensure_group(self, stream_key: str, consumer_group: str) -> None:
        try:
            await self._client.xgroup_create(stream_key, consumer_group, id="0", mkstream=True)
        except aioredis.ResponseError as e:
            if "BUSYGROUP" not in str(e):
                raise

    async def consume(
        self,
        stream_key: str,
        consumer_group: str,
        consumer_name: str,
        block_ms: int = 2000,
        count: int = 10,
    ) -> list[dict[str, Any]]:
        """Read and auto-ack messages from a consumer group."""
        await self._ensure_group(stream_key, consumer_group)
        results = await self._client.xreadgroup(
            groupname=consumer_group,
            consumername=consumer_name,
            streams={stream_key: ">"},
            count=count,
            block=block_ms,
        )
        if not results:
            return []
        messages = []
        for _stream, entries in results:
            for entry_id, fields in entries:
                await self._client.xack(stream_key, consumer_group, entry_id)
                messages.append({"entry_id": entry_id, **fields})
        return messages


class SessionStore:
    """Redis-backed server-side session store.

    Keys are stored as  session:{session_id}
    """

    _PREFIX = "session:"

    def __init__(self, client: Redis) -> None:
        self._client = client

    def _key(self, session_id: str) -> str:
        return f"{self._PREFIX}{session_id}"

    async def set(self, session_id: str, data: dict[str, Any], ttl: int) -> None:
        await self._client.set(self._key(session_id), json.dumps(data), ex=ttl)

    async def get(self, session_id: str) -> dict[str, Any] | None:
        raw = await self._client.get(self._key(session_id))
        return json.loads(raw) if raw is not None else None

    async def delete(self, session_id: str) -> None:
        await self._client.delete(self._key(session_id))

    async def refresh_ttl(self, session_id: str, ttl: int) -> None:
        await self._client.expire(self._key(session_id), ttl)
