from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import FastAPI


OPENAPI_TAGS: list[dict[str, Any]] = [
    {
        "name": "users",
        "description": "User registration, authentication, and profile management.",
    },
    {
        "name": "system",
        "description": "Health checks and operational status endpoints.",
    },
]

_SECURITY_SCHEMES: dict[str, Any] = {
    "cookieAuth": {
        "type": "apiKey",
        "in": "cookie",
        "name": "session_id",
        "description": "HTTP-only session cookie set on `POST /api/v1/users/login`.",
    },
    "csrfToken": {
        "type": "apiKey",
        "in": "header",
        "name": "X-CSRF-Token",
        "description": (
            "CSRF token required on all mutating requests (POST/PUT/PATCH/DELETE). "
            "Obtain it from the `x-csrf-token` response header after login."
        ),
    },
}


def configure_openapi(app: FastAPI) -> None:
    """Inject security schemes into the generated OpenAPI schema."""
    original_openapi = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = original_openapi()
        schema.setdefault("components", {}).setdefault("securitySchemes", {}).update(
            _SECURITY_SCHEMES
        )
        app.openapi_schema = schema
        return schema

    app.openapi = openapi  # type: ignore[method-assign]
