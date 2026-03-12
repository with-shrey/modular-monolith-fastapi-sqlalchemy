"""Unit tests for SessionManager (no Redis needed)."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock

from app.infrastructure.auth.session import SessionManager


def _make_manager(store: Any = None) -> SessionManager:
    store = store or MagicMock()
    return SessionManager(store, secret_key="a" * 32, ttl=3600)


def _mock_request() -> Any:
    req = MagicMock()
    req.client.host = "127.0.0.1"
    req.headers.get = MagicMock(return_value="TestAgent/1.0")
    return req


async def test_create_session_stores_in_redis() -> None:
    store = MagicMock()
    store.set = AsyncMock()
    manager = _make_manager(store)
    cookie = await manager.create_session("u1", "a@b.com", ["user"], _mock_request())
    assert isinstance(cookie, str)
    store.set.assert_called_once()


async def test_load_session_returns_data() -> None:
    store = MagicMock()
    store.set = AsyncMock()
    store.get = AsyncMock(
        return_value={
            "user_id": "u1",
            "email": "a@b.com",
            "roles": ["user"],
            "locale": "en",
            "ip": "127.0.0.1",
            "ua": "TestAgent",
            "created_at": "2024-01-01T00:00:00+00:00",
            "last_seen_at": "2024-01-01T00:00:00+00:00",
        }
    )
    manager = _make_manager(store)
    cookie = await manager.create_session("u1", "a@b.com", ["user"], _mock_request())
    session = await manager.load_session(cookie)
    assert session is not None
    assert session.user_id == "u1"


async def test_load_invalid_cookie_returns_none() -> None:
    manager = _make_manager()
    session = await manager.load_session("totally-invalid-cookie")
    assert session is None


async def test_destroy_calls_redis_delete() -> None:
    store = MagicMock()
    store.set = AsyncMock()
    store.delete = AsyncMock()
    manager = _make_manager(store)
    cookie = await manager.create_session("u1", "a@b.com", [], _mock_request())
    await manager.destroy_session(cookie)
    store.delete.assert_called_once()
