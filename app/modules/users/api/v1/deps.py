from __future__ import annotations

from typing import Any

from fastapi import Depends

from app.infrastructure.auth.dependencies import require_auth


def get_current_user(session: Any = Depends(require_auth)) -> Any:  # noqa: B008
    """Return the current authenticated session."""
    return session
