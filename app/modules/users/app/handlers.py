from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.infrastructure.auth.password import verify_password
from app.modules.users.app.responses import LoginResult, UserResult
from app.modules.users.domain.exceptions import (
    EmailAlreadyTakenError,
    InvalidCredentialsError,
    UserNotFoundError,
)
from app.modules.users.domain.model import User

if TYPE_CHECKING:
    from app.infrastructure.auth.session import SessionManager
    from app.modules.users.app.schemas import LoginRequest, RegisterUserRequest
    from app.modules.users.domain.repository import AbstractUserRepository
    from app.shared_kernel.infra.uow import UnitOfWork


async def handle_register_user(
    body: RegisterUserRequest, repo: AbstractUserRepository, uow: UnitOfWork
) -> UserResult:
    async with uow:
        existing = await repo.get_by_email(body.email)
        if existing:
            raise EmailAlreadyTakenError(body.email)
        user = User.register(body.email, body.password, body.display_name)
        await repo.add(user)
        uow.collect_events(*user.pop_events())
    return UserResult.from_domain(user)


async def handle_login_user(
    body: LoginRequest,
    repo: AbstractUserRepository,
    uow: UnitOfWork,
    session_manager: SessionManager,
    request: Any,
    locale: str,
) -> LoginResult:
    async with uow:
        user = await repo.get_by_email(body.email)
    if not user or not verify_password(body.password, user.hashed_password):
        raise InvalidCredentialsError()
    signed_cookie = await session_manager.create_session(
        str(user.id), user.email, ["user"], request, locale
    )
    return LoginResult(user=UserResult.from_domain(user), signed_cookie=signed_cookie)


async def handle_logout_user(session_cookie: str, session_manager: SessionManager) -> None:
    if session_cookie:
        await session_manager.destroy_session(session_cookie)


async def handle_get_current_user(
    user_id: str, repo: AbstractUserRepository, uow: UnitOfWork
) -> UserResult:
    async with uow:
        user = await repo.get_by_id(UUID(user_id))
    if not user:
        raise UserNotFoundError(user_id=user_id)
    return UserResult.from_domain(user)
