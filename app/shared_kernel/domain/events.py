from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast

from uuid_extensions import uuid7

if TYPE_CHECKING:
    from uuid import UUID


def _utcnow() -> datetime:
    return datetime.now(tz=UTC)


def _new_event_id() -> UUID:
    return cast("UUID", uuid7())


@dataclass(frozen=True)
class DomainEvent:
    """Immutable base class for all domain events.

    Uses UUID v7 for event_id to guarantee time-ordered IDs.
    """

    event_type: str
    aggregate_id: UUID
    aggregate_type: str
    payload: dict[str, Any]
    event_id: UUID = field(default_factory=_new_event_id)
    occurred_at: datetime = field(default_factory=_utcnow)
    schema_version: int = 1
