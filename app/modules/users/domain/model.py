from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from uuid_extensions import uuid7

from app.infrastructure.auth.password import hash_password
from app.modules.users.domain.events import UserEmailChanged, UserRegistered

if TYPE_CHECKING:
    from uuid import UUID

    from app.shared_kernel.domain.events import DomainEvent


@dataclass
class User:
    """User aggregate root."""

    id: UUID
    email: str
    hashed_password: str
    display_name: str
    is_active: bool
    created_at: datetime
    _events: list[DomainEvent] = field(default_factory=list, repr=False, compare=False)

    @classmethod
    def register(cls, email: str, password: str, display_name: str) -> User:
        """Factory method — creates a new User and raises UserRegistered event."""
        user_id = uuid7()
        now = datetime.now(tz=UTC)
        user = cls(
            id=user_id,
            email=email,
            hashed_password=hash_password(password),
            display_name=display_name,
            is_active=True,
            created_at=now,
        )
        user._events.append(
            UserRegistered(
                aggregate_id=user_id,
                payload={"email": email, "display_name": display_name},
            )
        )
        return user

    def change_email(self, new_email: str) -> None:
        """Update email and raise UserEmailChanged event."""
        old_email = self.email
        self.email = new_email
        self._events.append(
            UserEmailChanged(
                aggregate_id=self.id,
                payload={"old_email": old_email, "new_email": new_email},
            )
        )

    def pop_events(self) -> list[DomainEvent]:
        """Return and clear all pending domain events."""
        events = list(self._events)
        self._events.clear()
        return events
