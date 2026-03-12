from __future__ import annotations

import time
from typing import TYPE_CHECKING

import structlog
from asgi_correlation_id import correlation_id

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = structlog.get_logger(__name__)


class LoggingContextMiddleware:
    """Pure-ASGI middleware: binds request context into structlog and logs each request.

    Must be pure ASGI (not BaseHTTPMiddleware) so that OpenTelemetry span context
    propagates unbroken through the full middleware stack. BaseHTTPMiddleware creates
    an internal task boundary that resets contextvars, causing OTEL to start new root
    spans for DB/Redis calls instead of child spans under the HTTP request span.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=correlation_id.get() or "",
            method=scope.get("method", ""),
            path=scope.get("path", ""),
        )

        start = time.perf_counter()
        status_code: int | None = None

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message.get("status")
                # Span is still active here — bind trace context into structlog so
                # _inject_otel_context sees it and all log lines carry the same IDs.
                _bind_otel_context()
                duration_ms = round((time.perf_counter() - start) * 1000, 2)
                logger.info("request finished", status_code=status_code, duration_ms=duration_ms)
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            structlog.contextvars.clear_contextvars()


def _bind_otel_context() -> None:
    """Bind current OTEL trace_id / span_id into structlog contextvars."""
    try:
        from opentelemetry import trace

        ctx = trace.get_current_span().get_span_context()
        if ctx and ctx.is_valid:
            structlog.contextvars.bind_contextvars(
                trace_id=format(ctx.trace_id, "032x"),
                span_id=format(ctx.span_id, "016x"),
            )
    except Exception:
        pass
