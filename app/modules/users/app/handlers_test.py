"""Unit tests for command handlers using in-memory fakes."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.modules.users.app.handlers import handle_register_user
from app.modules.users.app.schemas import RegisterUserRequest
from app.modules.users.domain.exceptions import EmailAlreadyTakenError
from app.modules.users.domain.model import User


def _fake_uow() -> Any:
    uow = MagicMock()
    uow.collect_events = MagicMock()
    return uow


async def test_register_user_creates_user() -> None:
    repo = MagicMock()
    repo.get_by_email = AsyncMock(return_value=None)
    repo.add = AsyncMock()
    body = RegisterUserRequest(email="a@b.com", password="password1", display_name="Alice")
    result = await handle_register_user(body, repo, _fake_uow())
    assert result.email == "a@b.com"
    repo.add.assert_called_once()


async def test_register_duplicate_email_raises() -> None:
    existing_user = User.register("a@b.com", "password1", "Alice")
    repo = MagicMock()
    repo.get_by_email = AsyncMock(return_value=existing_user)
    body = RegisterUserRequest(email="a@b.com", password="password1", display_name="Bob")
    with pytest.raises(EmailAlreadyTakenError):
        await handle_register_user(body, repo, _fake_uow())


async def test_register_collects_events() -> None:
    repo = MagicMock()
    repo.get_by_email = AsyncMock(return_value=None)
    repo.add = AsyncMock()
    uow = _fake_uow()
    body = RegisterUserRequest(email="a@b.com", password="password1", display_name="Alice")
    await handle_register_user(body, repo, uow)
    uow.collect_events.assert_called_once()
