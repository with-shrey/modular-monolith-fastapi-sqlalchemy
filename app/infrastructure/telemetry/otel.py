from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import FastAPI


def init_otel(
    service_name: str,
    service_version: str,
    otlp_endpoint: str,
    otlp_protocol: str = "grpc",
    sampler_name: str = "parentbased_always_on",
    sampler_arg: float = 1.0,
    app: FastAPI | None = None,
) -> None:
    """Initialise the OpenTelemetry SDK with OTLP export for traces and metrics.

    Call once at application startup before any other OTEL usage.
    Auto-instruments FastAPI, SQLAlchemy, Redis, httpx, and stdlib logging.
    """
    from opentelemetry import metrics, trace
    from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.logging import LoggingInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create(
        {
            "service.name": service_name,
            "service.version": service_version,
        }
    )

    # Traces
    sampler = _build_sampler(sampler_name, sampler_arg)
    tracer_provider = TracerProvider(sampler=sampler, resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint, insecure=True))
    )
    trace.set_tracer_provider(tracer_provider)

    # Metrics
    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=otlp_endpoint, insecure=True),
        export_interval_millis=30_000,
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)

    # Logs
    import logging

    from opentelemetry._logs import set_logger_provider
    from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
    from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor

    log_provider = LoggerProvider(resource=resource)
    log_provider.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter(endpoint=otlp_endpoint, insecure=True))
    )
    set_logger_provider(log_provider)
    logging.getLogger().addHandler(
        LoggingHandler(level=logging.NOTSET, logger_provider=log_provider)
    )

    # Auto-instrumentation
    if app is not None:
        FastAPIInstrumentor.instrument_app(app)
    # SQLAlchemy is instrumented separately via instrument_sqlalchemy(engine) after
    # the async engine is created, so that sync_engine is available for the hook.
    RedisInstrumentor().instrument()
    HTTPXClientInstrumentor().instrument()
    LoggingInstrumentor().instrument(set_logging_format=True)


def instrument_sqlalchemy(engine: Any) -> None:
    """Instrument an async SQLAlchemy engine for OTEL tracing.

    Must be called after the engine is created (engine.sync_engine is required
    so the instrumentation hooks into the underlying sync connection pool events).
    """
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)


def _build_sampler(name: str, arg: float) -> Any:
    from opentelemetry.sdk.trace.sampling import (
        ALWAYS_ON,
        ParentBasedTraceIdRatio,
    )

    if name == "always_on":
        return ALWAYS_ON
    if name in ("parentbased_always_on", "parentbased_traceidratio"):
        return ParentBasedTraceIdRatio(arg)
    return ALWAYS_ON
