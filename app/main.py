from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, cast

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.infrastructure.gateway.request_id import CorrelationIdMiddleware
from app.infrastructure.gateway.security_headers import SecurityHeadersMiddleware
from app.infrastructure.gateway.validation_handler import validation_exception_handler
from app.infrastructure.logging import configure_logging
from app.infrastructure.logging.middleware import LoggingContextMiddleware
from app.infrastructure.telemetry.crash_reporter import CrashReporter
from app.settings import get_settings
from app.shared_kernel.i18n.middleware import LocaleMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI) -> Any:
    settings = get_settings()

    configure_logging(log_level=settings.log_level, log_format=settings.log_format)

    from app.infrastructure.telemetry.otel import init_otel, instrument_sqlalchemy

    init_otel(
        service_name=settings.otel_service_name,
        service_version=settings.otel_service_version,
        otlp_endpoint=settings.otel_exporter_otlp_endpoint,
        otlp_protocol=settings.otel_exporter_otlp_protocol,
        sampler_name=settings.otel_traces_sampler,
        sampler_arg=settings.otel_traces_sampler_arg,
        app=app,
    )
    # Starlette 0.36+ builds middleware_stack on the first __call__ (lifespan),
    # so instrument_app's build_middleware_stack patch is installed too late.
    # Resetting to None forces a rebuild on the first HTTP request, ensuring
    # OpenTelemetryMiddleware is included in the stack.
    app.middleware_stack = None

    from app.infrastructure.auth.session import SessionManager
    from app.shared_kernel.infra.db import create_engine, create_session_factory
    from app.shared_kernel.infra.redis import SessionStore, create_redis_client

    engine = create_engine(
        settings.database_url,
        debug=settings.debug,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
    )
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)

    # Instrument the async engine's underlying sync engine so SQLAlchemy spans
    # are created as children of the active HTTP request span.
    instrument_sqlalchemy(engine)

    # Pre-warm the connection pool so the first request doesn't pay the TCP
    # connect + PostgreSQL auth cost (~20-30ms per connection).
    from sqlalchemy import text

    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))

    redis_client = create_redis_client(settings.redis_url)
    app.state.redis_client = redis_client
    app.state.session_manager = SessionManager(
        store=SessionStore(redis_client),
        secret_key=settings.session_secret_key.get_secret_value(),
        ttl=settings.session_ttl,
        cookie_name=settings.session_cookie_name,
    )

    yield

    await engine.dispose()
    await redis_client.aclose()


def create_app() -> FastAPI:
    settings = get_settings()

    is_production = settings.app_env == "production"
    app = FastAPI(
        title="Flighit API",
        version=settings.app_version,
        lifespan=lifespan,
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        openapi_url=None if is_production else "/openapi.json",
    )

    app.add_exception_handler(RequestValidationError, cast("Any", validation_exception_handler))

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Any, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            {
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": "NOT_FOUND",
                    "path": request.url.path,
                }
            },
            status_code=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Any, exc: Exception) -> JSONResponse:
        CrashReporter.record(exc, {"path": str(request.url.path)})
        return JSONResponse(
            {
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected error occurred",
                    "error": str(exc) if not is_production else "INTERNAL_ERROR",
                }
            },
            status_code=500,
        )

    # Middleware — last added = outermost (first to see request, last to see response)
    from app.infrastructure.auth.middleware import CSRFMiddleware
    from app.infrastructure.gateway.timeout import TimeoutMiddleware

    if settings.request_timeout > 0:
        app.add_middleware(TimeoutMiddleware, timeout=settings.request_timeout)
    app.add_middleware(SecurityHeadersMiddleware, production=is_production)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Timestamp", "X-Locale"],
    )
    app.add_middleware(LoggingContextMiddleware)
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(LocaleMiddleware, default_locale=settings.default_locale)
    app.add_middleware(CSRFMiddleware, enabled=settings.csrf_enabled)

    # Domain modules self-register their own middleware and routes
    from app.modules.users import register as register_users

    register_users(app)

    from app.infrastructure.gateway.health import router as health_router

    app.include_router(health_router)

    return app


app = create_app()
