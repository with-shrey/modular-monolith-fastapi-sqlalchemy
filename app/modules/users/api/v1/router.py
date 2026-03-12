from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.infrastructure.logging import get_logger
from app.modules.users.api.v1.deps import get_current_user
from app.modules.users.app.handlers import (
    handle_get_current_user,
    handle_login_user,
    handle_logout_user,
    handle_register_user,
)
from app.modules.users.app.responses import UserResult  # noqa: TC001
from app.modules.users.app.schemas import LoginRequest, RegisterUserRequest  # noqa: TC001
from app.modules.users.domain.exceptions import (
    EmailAlreadyTakenError,
    InvalidCredentialsError,
    UserNotFoundError,
)

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterUserRequest,
    request: Request,
) -> UserResult:
    try:
        result = await handle_register_user(body, request.state.user_repo, request.state.uow)
    except EmailAlreadyTakenError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return result


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
) -> UserResult:
    try:
        get_logger().info("Login request")
        result = await handle_login_user(
            body,
            request.state.user_repo,
            request.state.uow,
            request.state.session_manager,
            request,
            getattr(request.state, "locale", "en"),
        )
    except InvalidCredentialsError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": e.code, "message": str(e)},
        ) from e
    response.set_cookie(
        key=request.state.session_manager.cookie_name,
        value=result.signed_cookie,
        httponly=True,
        secure=False,
        samesite="lax",
    )
    return result.user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response) -> None:
    session_manager = request.state.session_manager
    session_cookie = request.cookies.get(session_manager.cookie_name) or ""
    await handle_logout_user(session_cookie, session_manager)
    response.delete_cookie(key=session_manager.cookie_name)


@router.get("/me")
async def me(
    request: Request,
    session: Any = Depends(get_current_user),  # noqa: B008
) -> UserResult:
    try:
        result = await handle_get_current_user(
            session.user_id, request.state.user_repo, request.state.uow
        )
    except UserNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    return result
