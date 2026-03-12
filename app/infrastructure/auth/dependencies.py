from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, Request, status


def get_session(request: Request) -> Any:
    """Dependency that returns the current session or None."""
    return getattr(request.state, "session", None)


def require_auth(session: Any = Depends(get_session)) -> Any:  # noqa: B008
    """Dependency that raises 401 if request is unauthenticated."""
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHENTICATED", "message": "Authentication required"},
        )
    return session


def require_role(role: str) -> Any:
    """Dependency factory that raises 403 if user lacks the required role."""

    def _check(session: Any = Depends(require_auth)) -> Any:  # noqa: B008
        if role not in (session.roles or []):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "FORBIDDEN", "message": f"Role '{role}' required"},
            )
        return session

    return _check
