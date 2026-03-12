from __future__ import annotations

import dataclasses
import time
from typing import Any
from uuid import UUID

import pytest

from app.shared_kernel.domain.events import DomainEvent


def _make_event(**kwargs: Any) -> DomainEvent:
    event_type: str = kwargs.get("event_type", "test.happened")
    aggregate_id: UUID = kwargs.get("aggregate_id", UUID("00000000-0000-0000-0000-000000000001"))
    aggregate_type: str = kwargs.get("aggregate_type", "TestAggregate")
    payload: dict[str, Any] = kwargs.get("payload", {"key": "value"})
    return DomainEvent(
        event_type=event_type,
        aggregate_id=aggregate_id,
        aggregate_type=aggregate_type,
        payload=payload,
    )


def test_event_has_uuid_v7_id() -> None:
    event = _make_event()
    assert isinstance(event.event_id, UUID)
    # UUID v7 has version bits = 7
    assert (event.event_id.int >> 76) & 0xF == 7


def test_sequential_events_are_time_ordered() -> None:
    e1 = _make_event()
    time.sleep(0.001)
    e2 = _make_event()
    assert e1.event_id < e2.event_id


def test_event_is_frozen() -> None:
    event = _make_event()
    with pytest.raises(dataclasses.FrozenInstanceError):
        event.event_type = "mutated"  # type: ignore[misc]


def test_event_defaults() -> None:
    event = _make_event()
    assert event.schema_version == 1
    assert event.occurred_at is not None


def test_event_payload_stored() -> None:
    event = _make_event(payload={"amount": 100})
    assert event.payload["amount"] == 100
