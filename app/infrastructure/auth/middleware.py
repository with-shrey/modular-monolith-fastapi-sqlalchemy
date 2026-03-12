from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

_CSRF_SAFE_METHODS = {b"GET", b"HEAD", b"OPTIONS", b"TRACE"}

_CSRF_REJECTED = json.dumps(
    {"error": {"code": "CSRF_VALIDATION_FAILED", "message": "CSRF token mismatch"}}
).encode()


class CSRFMiddleware:
    """Double-submit CSRF protection.

    On login, the app sets a readable csrf_token cookie.
    Mutating requests must include X-CSRF-Token header matching the cookie.
    """

    def __init__(self, app: ASGIApp, enabled: bool = True) -> None:
        self.app = app
        self._enabled = enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self._enabled:
            await self.app(scope, receive, send)
            return

        method: bytes = scope.get("method", b"GET")
        if isinstance(method, str):
            method = method.encode()

        if method in _CSRF_SAFE_METHODS:
            await self.app(scope, receive, send)
            return

        headers: list[tuple[bytes, bytes]] = scope.get("headers", [])
        cookies = _parse_cookies(headers)
        csrf_header = _get_header(headers, b"x-csrf-token")

        csrf_cookie = cookies.get("csrf_token")
        if not csrf_cookie or not csrf_header or csrf_cookie != csrf_header:
            await send(
                {
                    "type": "http.response.start",
                    "status": 403,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": _CSRF_REJECTED})
            return

        await self.app(scope, receive, send)


def _parse_cookies(headers: list[tuple[bytes, bytes]]) -> dict[str, str]:
    for name, value in headers:
        if name.lower() == b"cookie":
            return {
                k.strip(): v.strip()
                for part in value.decode().split(";")
                if "=" in part
                for k, v in [part.split("=", 1)]
            }
    return {}


def _get_header(headers: list[tuple[bytes, bytes]], key: bytes) -> str | None:
    for name, value in headers:
        if name.lower() == key:
            return value.decode()
    return None
