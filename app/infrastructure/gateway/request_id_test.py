"""Integration tests for request ID middleware."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.infrastructure.gateway.request_id import CorrelationIdMiddleware
from app.infrastructure.gateway.security_headers import SecurityHeadersMiddleware


@pytest.fixture
def app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(CorrelationIdMiddleware)

    @app.get("/ping")
    def ping() -> dict[str, bool]:
        return {"ok": True}

    return app


def test_request_id_generated(app: FastAPI) -> None:
    client = TestClient(app)
    resp = client.get("/ping")
    assert "x-request-id" in resp.headers
    assert len(resp.headers["x-request-id"]) > 0


def test_request_id_propagated(app: FastAPI) -> None:
    client = TestClient(app)
    resp = client.get("/ping", headers={"X-Request-ID": "550e8400-e29b-41d4-a716-446655440000"})
    assert resp.headers["x-request-id"] == "550e8400-e29b-41d4-a716-446655440000"


def test_security_headers_present(app: FastAPI) -> None:
    client = TestClient(app)
    resp = client.get("/ping")
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert "strict-transport-security" in resp.headers
