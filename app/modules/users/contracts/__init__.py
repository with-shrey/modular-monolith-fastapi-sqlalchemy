from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from uuid import UUID


@dataclass(frozen=True)
class UserSummary:
    id: UUID
    email: str
    display_name: str
    is_active: bool


class UserQueryService(Protocol):
    async def get_by_id(self, user_id: UUID) -> UserSummary | None: ...
    async def exists(self, user_id: UUID) -> bool: ...
