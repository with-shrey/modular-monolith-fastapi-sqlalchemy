"""Unit tests for users API router using in-memory fakes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.infrastructure.auth.session import SessionData
from app.modules.users.api.v1.router import router


def _make_user(email: str = "test@example.com") -> Any:
    u = MagicMock()
    u.id = uuid4()
    u.email = email
    u.display_name = "Test User"
    u.is_active = True
    u.created_at = datetime.now(tz=UTC)
    u.hashed_password = __import__(
        "app.infrastructure.auth.password", fromlist=["hash_password"]
    ).hash_password("password123")
    return u


def _make_app(user: Any = None, session: Any = None) -> FastAPI:
    app = FastAPI()
    app.include_router(router)

    @app.middleware("http")
    async def inject_state(request: Any, call_next: Any) -> Any:
        mock_repo = MagicMock()
        mock_repo.get_by_email = AsyncMock(return_value=user)
        mock_repo.get_by_id = AsyncMock(return_value=user)
        mock_repo.add = AsyncMock()
        request.state.user_repo = mock_repo
        request.state.uow = MagicMock(collect_events=MagicMock())
        request.state.locale = "en"

        mock_sm = MagicMock()
        mock_sm.cookie_name = "session_id"
        mock_sm.create_session = AsyncMock(return_value="signed-cookie-value")
        mock_sm.destroy_session = AsyncMock()
        mock_sm.load_session = AsyncMock(return_value=session)
        request.state.session_manager = mock_sm
        request.state.session = session
        return await call_next(request)

    return app


def test_register_success() -> None:
    app = _make_app(user=None)
    # Override get_by_email to return None (no conflict)
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/users/register",
            json={
                "email": "new@example.com",
                "password": "secure123",
                "display_name": "New User",
            },
        )
    assert resp.status_code == 201
    assert "data" in resp.json()


def test_register_409_on_duplicate() -> None:
    existing = _make_user("dup@example.com")
    app = _make_app(user=existing)
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/users/register",
            json={
                "email": "dup@example.com",
                "password": "password1",
                "display_name": "Dup",
            },
        )
    assert resp.status_code == 409


def test_login_success() -> None:
    user = _make_user("a@b.com")
    app = _make_app(user=user)
    with TestClient(app, cookies={}) as client:
        resp = client.post(
            "/api/v1/users/login", json={"email": "a@b.com", "password": "password123"}
        )
    assert resp.status_code == 200
    assert resp.json()["data"]["email"] == "a@b.com"


def test_login_wrong_password() -> None:
    user = _make_user("a@b.com")
    app = _make_app(user=user)
    with TestClient(app) as client:
        resp = client.post("/api/v1/users/login", json={"email": "a@b.com", "password": "wrong"})
    assert resp.status_code == 401


def test_me_unauthenticated() -> None:
    app = _make_app(user=None, session=None)
    with TestClient(app, raise_server_exceptions=False) as client:
        resp = client.get("/api/v1/users/me")
    assert resp.status_code == 401


def test_me_authenticated() -> None:
    user = _make_user("me@b.com")
    session = SessionData(
        user_id=str(user.id),
        email="me@b.com",
        roles=["user"],
        locale="en",
        ip="127.0.0.1",
        ua="test",
        created_at="2024-01-01T00:00:00+00:00",
        last_seen_at="2024-01-01T00:00:00+00:00",
    )
    app = _make_app(user=user, session=session)
    with TestClient(app) as client:
        resp = client.get("/api/v1/users/me")
    assert resp.status_code == 200
    assert resp.json()["data"]["email"] == "me@b.com"
