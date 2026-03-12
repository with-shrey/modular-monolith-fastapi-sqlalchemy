from __future__ import annotations

from typing import Any

from opentelemetry import metrics

_meter = metrics.get_meter("flighit")

# HTTP server request duration (histogram, seconds)
http_request_duration = _meter.create_histogram(
    "http.server.request.duration",
    unit="s",
    description="Duration of HTTP server requests",
)

# Outbox pending events (observable gauge)
_outbox_pending_callbacks: list[Any] = []


def _outbox_pending_observer(options: Any) -> Any:
    for cb in _outbox_pending_callbacks:
        yield from cb(options)


outbox_pending_gauge = _meter.create_observable_gauge(
    "events.outbox.pending",
    callbacks=[_outbox_pending_observer],
    description="Number of events pending relay in the outbox",
)

# Events published total (counter)
events_published = _meter.create_counter(
    "events.published.total",
    description="Total number of domain events published to Redis Streams",
)

# Errors unhandled total (counter)
errors_unhandled = _meter.create_counter(
    "errors.unhandled.total",
    description="Total number of unhandled exceptions recorded",
)

# Storage upload duration (histogram, seconds)
storage_upload_duration = _meter.create_histogram(
    "storage.upload.duration",
    unit="s",
    description="Duration of object storage upload operations",
)

# Active sessions (observable gauge)
_session_active_callbacks: list[Any] = []


def _session_active_observer(options: Any) -> Any:
    for cb in _session_active_callbacks:
        yield from cb(options)


session_active_gauge = _meter.create_observable_gauge(
    "session.active",
    callbacks=[_session_active_observer],
    description="Number of currently active user sessions",
)
