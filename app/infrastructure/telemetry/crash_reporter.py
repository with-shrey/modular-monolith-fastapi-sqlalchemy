from __future__ import annotations

from typing import Any

from opentelemetry import trace
from opentelemetry.trace import StatusCode

from app.infrastructure.telemetry.metrics import errors_unhandled


class CrashReporter:
    """Records exceptions as OTEL span events and increments error counter.

    Usage::

        try:
            risky_operation()
        except Exception as exc:
            CrashReporter.record(exc, {"user_id": "u123"})
            raise
    """

    @staticmethod
    def record(exc: BaseException, extra: dict[str, Any] | None = None) -> None:
        """Record an exception on the current span and increment the error counter."""
        span = trace.get_current_span()
        span.record_exception(exc)
        span.set_status(StatusCode.ERROR, str(exc))

        attributes: dict[str, Any] = {"exception.type": type(exc).__name__}
        if extra:
            for k, v in extra.items():
                attributes[f"app.{k}"] = str(v)
        span.set_attributes(attributes)

        errors_unhandled.add(1, {"exception.type": type(exc).__name__})
