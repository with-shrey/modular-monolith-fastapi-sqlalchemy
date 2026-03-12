from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.shared_kernel.domain.events import DomainEvent

if TYPE_CHECKING:
    from uuid import UUID


def UserRegistered(aggregate_id: UUID, payload: dict[str, Any]) -> DomainEvent:
    """Factory for UserRegistered domain event."""
    return DomainEvent(
        event_type="user.registered",
        aggregate_id=aggregate_id,
        aggregate_type="User",
        payload=payload,
    )


def UserEmailChanged(aggregate_id: UUID, payload: dict[str, Any]) -> DomainEvent:
    """Factory for UserEmailChanged domain event."""
    return DomainEvent(
        event_type="user.email_changed",
        aggregate_id=aggregate_id,
        aggregate_type="User",
        payload=payload,
    )
