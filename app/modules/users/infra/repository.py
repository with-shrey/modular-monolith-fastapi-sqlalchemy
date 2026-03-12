from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from app.modules.users.domain.model import User
from app.modules.users.infra.orm import UserRow

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession


class SQLUserRepository:
    """SQLAlchemy implementation of AbstractUserRepository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, user: User) -> None:
        row = UserRow(
            id=user.id,
            email=user.email,
            hashed_password=user.hashed_password,
            display_name=user.display_name,
            is_active=user.is_active,
            created_at=user.created_at,
        )
        self._session.add(row)

    async def get_by_id(self, user_id: UUID) -> User | None:
        result = await self._session.execute(select(UserRow).where(UserRow.id == user_id))
        row = result.scalar_one_or_none()
        return self._to_domain(row) if row else None

    async def get_by_email(self, email: str) -> User | None:
        result = await self._session.execute(select(UserRow).where(UserRow.email == email))
        row = result.scalar_one_or_none()
        return self._to_domain(row) if row else None

    async def save(self, user: User) -> None:
        result = await self._session.execute(select(UserRow).where(UserRow.id == user.id))
        row = result.scalar_one_or_none()
        if row:
            row.email = user.email
            row.hashed_password = user.hashed_password
            row.display_name = user.display_name
            row.is_active = user.is_active

    @staticmethod
    def _to_domain(row: UserRow) -> User:
        return User(
            id=row.id,
            email=row.email,
            hashed_password=row.hashed_password,
            display_name=row.display_name,
            is_active=row.is_active,
            created_at=row.created_at,
        )
