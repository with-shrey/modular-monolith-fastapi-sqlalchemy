from __future__ import annotations

from typing import TYPE_CHECKING

from starlette.datastructures import State

from app.modules.users.infra.repository import SQLUserRepository
from app.shared_kernel.infra.outbox import OutboxRepository
from app.shared_kernel.infra.uow import UnitOfWork

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send


class RequestStateMiddleware:
    """Pure-ASGI middleware: bind per-request DB resources and session manager to scope state.

    Must be pure ASGI (not BaseHTTPMiddleware) so that OpenTelemetry span context
    propagates unbroken into SQLAlchemy and Redis operations executed in route handlers.

    Sets on every request:
    - request.state.uow             UnitOfWork (transaction boundary)
    - request.state.user_repo       SQLUserRepository
    - request.state.session_manager SessionManager (singleton from app.state)
    - request.state.session         SessionData | None (loaded from cookie)
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        app_state = scope["app"].state
        session_factory = app_state.session_factory
        session_manager = app_state.session_manager

        # Parse cookies from headers
        headers: list[tuple[bytes, bytes]] = scope.get("headers", [])
        signed_cookie = _get_cookie(headers, session_manager.cookie_name)

        if not isinstance(scope.get("state"), State):
            scope["state"] = State()
        state: State = scope["state"]
        state.session_manager = session_manager

        if signed_cookie:
            session_data = await session_manager.load_session(signed_cookie)
            state.session = session_data
            if session_data:
                await session_manager.refresh_session(signed_cookie)
        else:
            state.session = None

        async with session_factory() as db_session:
            state.uow = UnitOfWork(db_session, schema="users", outbox_repo=OutboxRepository())
            state.user_repo = SQLUserRepository(db_session)
            await self.app(scope, receive, send)


def _get_cookie(headers: list[tuple[bytes, bytes]], name: str) -> str | None:
    for header_name, value in headers:
        if header_name.lower() == b"cookie":
            for part in value.decode().split(";"):
                part = part.strip()
                if "=" in part:
                    k, v = part.split("=", 1)
                    if k.strip() == name:
                        return v.strip()
    return None
