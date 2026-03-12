"""Integration tests for Redis infrastructure using testcontainers[redis]."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Generator

import pytest

from app.shared_kernel.infra.redis import RedisEventConsumer, RedisEventPublisher, SessionStore

pytestmark = pytest.mark.skipif(
    __import__("subprocess").run(["docker", "info"], capture_output=True, timeout=5).returncode
    != 0,
    reason="Docker not available",
)


@pytest.fixture(scope="module")
def redis_url() -> Generator[str, None, None]:
    from testcontainers.redis import RedisContainer

    with RedisContainer("redis:7-alpine") as rc:
        yield f"redis://{rc.get_container_host_ip()}:{rc.get_exposed_port(6379)}/0"


@pytest.fixture(scope="module")
def redis_client(redis_url: str) -> Generator[Any, None, None]:
    from app.shared_kernel.infra.redis import create_redis_client

    client = create_redis_client(redis_url)
    yield client


async def test_session_set_get(redis_client: Any) -> None:
    store = SessionStore(redis_client)
    await store.set("sess1", {"user_id": "u1", "email": "a@b.com"}, ttl=60)
    data = await store.get("sess1")
    assert data == {"user_id": "u1", "email": "a@b.com"}


async def test_session_delete(redis_client: Any) -> None:
    store = SessionStore(redis_client)
    await store.set("sess2", {"x": 1}, ttl=60)
    await store.delete("sess2")
    assert await store.get("sess2") is None


async def test_session_missing_returns_none(redis_client: Any) -> None:
    store = SessionStore(redis_client)
    assert await store.get("nonexistent") is None


async def test_event_publish_consume(redis_client: Any) -> None:
    from uuid import uuid4

    from app.shared_kernel.domain.events import DomainEvent

    publisher = RedisEventPublisher(redis_client)
    consumer = RedisEventConsumer(redis_client)
    stream = "test:events"
    group = "test-group"
    event = DomainEvent(
        event_type="test.happened",
        aggregate_id=uuid4(),
        aggregate_type="TestAggregate",
        payload={"key": "value"},
    )
    await publisher.publish(stream, event)
    messages = await consumer.consume(stream, group, "worker-1", block_ms=1000)
    assert len(messages) == 1
    assert messages[0]["event_type"] == "test.happened"
