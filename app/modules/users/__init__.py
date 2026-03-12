from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import FastAPI


def register(app: FastAPI) -> None:
    """Self-register the users module: middleware + router."""
    from app.modules.users.api.v1.router import router
    from app.modules.users.infra.middleware import RequestStateMiddleware

    app.add_middleware(RequestStateMiddleware)
    app.include_router(router)
