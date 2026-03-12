from __future__ import annotations

import logging
import sys
from typing import Any

import structlog


def _inject_otel_context(logger: Any, method: str, event_dict: Any) -> Any:
    """Inject current OTEL trace_id and span_id into the log record."""
    try:
        from opentelemetry import trace

        span = trace.get_current_span()
        ctx = span.get_span_context()
        if ctx and ctx.is_valid:
            event_dict["trace_id"] = format(ctx.trace_id, "032x")
            event_dict["span_id"] = format(ctx.span_id, "016x")
    except Exception:
        pass
    return event_dict


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a structlog logger bound to the shared pipeline.

    All loggers automatically include:
    - request_id, method, path  (bound per-request by LoggingContextMiddleware)
    - trace_id, span_id         (injected by _inject_otel_context)
    """
    from typing import cast

    return cast("structlog.stdlib.BoundLogger", structlog.get_logger(name))


def configure_logging(log_level: str = "INFO", log_format: str = "console") -> None:
    """Set up structlog with OTEL context injection.

    log_format: 'console' (coloured, human-readable) or 'json' (production)
    """
    from typing import cast

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _inject_otel_context,
        structlog.processors.StackInfoRenderer(),
    ]

    renderer: Any
    if log_format == "json":
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=cast("Any", shared_processors)
        + [
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processor=renderer,
        foreign_pre_chain=cast("Any", shared_processors),
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
