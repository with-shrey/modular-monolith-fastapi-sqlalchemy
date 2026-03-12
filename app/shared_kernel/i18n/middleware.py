from __future__ import annotations

from typing import TYPE_CHECKING

from starlette.datastructures import State

from app.shared_kernel.i18n.translator import _DEFAULT, _SUPPORTED, set_locale

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

_LANG_HEADER = b"accept-language"


def _parse_accept_language(header: str) -> str:
    """Return the first supported locale from Accept-Language header."""
    for part in header.split(","):
        tag = part.strip().split(";")[0].strip()
        if tag in _SUPPORTED:
            return tag
        prefix = tag.split("-")[0]
        for supported in _SUPPORTED:
            if supported.startswith(prefix):
                return supported
    return _DEFAULT


class LocaleMiddleware:
    """Resolve request locale from: ?lang= > Accept-Language > default.

    Stores resolved locale in scope state and binds it to the translator's
    ContextVar so all log/error messages use the right language.
    """

    def __init__(self, app: ASGIApp, default_locale: str = _DEFAULT) -> None:
        self.app = app
        self._default = default_locale

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        locale = _resolve_locale(scope, self._default)

        # Starlette stores request.state in scope["state"] as a State object
        if not isinstance(scope.get("state"), State):
            scope["state"] = State()
        scope["state"].locale = locale

        set_locale(locale)
        await self.app(scope, receive, send)


def _resolve_locale(scope: Scope, default: str) -> str:
    # Query param ?lang=
    query_string: bytes = scope.get("query_string") or b""
    for part in query_string.decode().split("&"):
        if part.startswith("lang="):
            tag: str = part[5:]
            if tag in _SUPPORTED:
                return tag

    # Accept-Language header
    headers: list[tuple[bytes, bytes]] = scope.get("headers") or []
    for name, value in headers:
        if name.lower() == _LANG_HEADER:
            locale = _parse_accept_language(value.decode())
            if locale != default:
                return locale
            break

    return default
