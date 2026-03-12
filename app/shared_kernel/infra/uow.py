from __future__ import annotations

from typing import TYPE_CHECKING, Self

if TYPE_CHECKING:
    from types import TracebackType

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.shared_kernel.domain.events import DomainEvent
    from app.shared_kernel.infra.outbox import OutboxRepository


class UnitOfWork:
    """Async context manager wrapping a database transaction.

    Ensures domain events collected during the transaction are atomically
    written to the outbox on commit. On exception, everything rolls back.

    Usage::

        async with UnitOfWork(session, schema="users", outbox_repo=outbox) as uow:
            user = User.register(email, password)
            await repo.add(user)
            uow.collect_events(*user._events)
        # => commit: user row + events in outbox written together
    """

    def __init__(
        self,
        session: AsyncSession,
        schema: str,
        outbox_repo: OutboxRepository,
    ) -> None:
        self._session = session
        self._schema = schema
        self._outbox_repo = outbox_repo
        self._events: list[DomainEvent] = []

    async def __aenter__(self) -> Self:
        await self._session.begin()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            await self._session.rollback()
            return
        await self.flush_to_outbox()
        await self._session.commit()

    def collect_events(self, *events: DomainEvent) -> None:
        """Stage domain events to be written to outbox on commit."""
        self._events.extend(events)

    async def flush_to_outbox(self) -> None:
        """Insert all staged events into the outbox and clear the list."""
        for event in self._events:
            await self._outbox_repo.insert(self._session, event, self._schema)
        self._events.clear()

    @property
    def session(self) -> AsyncSession:
        return self._session
