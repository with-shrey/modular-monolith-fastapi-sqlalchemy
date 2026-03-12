# Product Requirements Document
## Modular Monolith Backend — Python / FastAPI
**Version:** 2.0
**Status:** Draft
**Author:** Engineering
**Last Updated:** 2026-03-12
**Changelog (v2):** Co-located tests; OTEL-native crash reporting (Sentry removed); OTEL metrics pipeline; request-ID at gateway; request+trace IDs in all logs; `.env` file support; full instrumentation coverage; 422 structured validation errors; MinIO / S3 object storage; i18n for errors, messages, and DB content; rate limiting deferred to v2; session-cookie authentication.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Goals & Non-Goals](#2-goals--non-goals)
3. [Architecture](#3-architecture)
4. [Domain-Driven Design Principles](#4-domain-driven-design-principles)
5. [Domain Event System](#5-domain-event-system)
6. [Project Structure](#6-project-structure)
7. [Technology Stack](#7-technology-stack)
8. [Service Boundaries & Contracts](#8-service-boundaries--contracts)
9. [Database Design](#9-database-design)
10. [Observability](#10-observability)
11. [Security & Authentication](#11-security--authentication)
12. [API Design Standards](#12-api-design-standards)
13. [Internationalisation (i18n)](#13-internationalisation-i18n)
14. [Object Storage — MinIO / S3](#14-object-storage--minio--s3)
15. [Configuration & Environment](#15-configuration--environment)
16. [Migration Strategy](#16-migration-strategy)
17. [Testing Strategy](#17-testing-strategy)
18. [Non-Functional Requirements](#18-non-functional-requirements)
19. [Package Manifest](#19-package-manifest)
20. [Development Conventions](#20-development-conventions)
21. [Open Questions](#21-open-questions)

---

## 1. Overview

This document describes the architecture and requirements for a **production-grade modular monolith** built on FastAPI. The system is designed to be deployed as a single process while maintaining strict internal boundaries between domains — enabling a future migration to microservices with minimal refactoring.

The system applies **Domain-Driven Design (DDD)** to organise logic, uses **PostgreSQL schemas** to isolate data per domain, and implements a **Transactional Outbox Pattern** backed by PostgreSQL to guarantee at-least-once delivery of domain events.

The observability stack is **entirely OpenTelemetry-native** — traces, metrics, and crash/exception reporting all flow through the OTEL SDK and a local collector, making the system portable across backends (Jaeger, Grafana Tempo, Prometheus, Elastic) without vendor lock-in. This is particularly important for deployment in environments where third-party SaaS error trackers are unavailable.

---

## 2. Goals & Non-Goals

### Goals

- Enforce hard domain boundaries through contracts (interfaces) and shared domain event types — no cross-domain model imports
- Guarantee domain event delivery via an outbox pattern stored in the same transaction as the aggregate mutation
- Allow event subscribers to retry failed processing via a persistent inbox / processing log
- Provide per-domain schema isolation in PostgreSQL with independent Alembic migration environments
- Expose a single FastAPI application with structured, versioned HTTP routes per domain
- Instrument every layer (HTTP, SQL, Redis, httpx, S3, outbox worker) with OTEL traces and metrics; capture exceptions as OTEL span events — no external error tracker required
- Generate a canonical `Request-ID` at the gateway middleware layer and propagate it through logs, traces, and HTTP response headers
- Secure the API with session-cookie-based authentication and security headers from day one
- Support i18n for API error messages, system messages, and multilingual content stored in the database
- Use `uv` as the exclusive package manager and virtual-environment tool
- Use MinIO (S3-compatible) for object storage, switchable to AWS S3 by changing configuration only
- Be runnable locally with a single `docker compose up` command

### Non-Goals

- Rate limiting — deferred to v2
- Building a microservices orchestration layer (Kubernetes, service mesh) — future concern
- Supporting message brokers (Kafka, RabbitMQ) in v1 — Redis Streams are the async transport; Postgres outbox is the durability layer
- Multi-tenancy at the database level in v1

---

## 3. Architecture

```
                        Incoming Request
                              |
                    +---------v----------+
                    |  Gateway Middleware |
                    |  * Generate         |
                    |    X-Request-ID     |
                    |  * Inject into OTEL |
                    |    baggage & logs   |
                    |  * Security headers |
                    +---------+----------+
                              |
+-----------------------------v----------------------------------------------+
|                        FastAPI Process                                      |
|                                                                             |
|  +-----------+   +-----------+   +-----------+                             |
|  | Domain A  |   | Domain B  |   | Domain C  |  ...                        |
|  |           |   |           |   |           |                             |
|  | api/      |   | api/      |   | api/      |                             |
|  | app/      |   | app/      |   | app/      |                             |
|  | domain/   |   | domain/   |   | domain/   |                             |
|  | infra/    |   | infra/    |   | infra/    |                             |
|  | tests/ <--+---+-- co-located unit + integration tests                   |
|  +-----------+   +-----------+   +-----------+                             |
|        |               |               |                                   |
|        +---------------+---------------+                                   |
|                         |                                                  |
|              +----------v----------+                                       |
|              | Event Bus (internal) |                                       |
|              | Outbox Relay Worker  |                                       |
|              +----------+----------+                                       |
|                         |                                                  |
|              +----------v----------+                                       |
|              | Shared Kernel        |                                       |
|              | (types, base models, |                                       |
|              |  event contracts,    |                                       |
|              |  i18n, storage)      |                                       |
|              +---------------------+                                       |
+-----------------------------------------------------------------------------+
         |                |                    |
   +-----v------+   +-----v------+    +--------v------+
   | PostgreSQL  |   |    Redis    |    | MinIO / S3     |
   | (per-schema)|   | (streams,   |    | (object store) |
   |  + outbox   |   |  sessions,  |    +---------------+
   +------------+   |   cache)    |
                    +-------------+
```

---

## 4. Domain-Driven Design Principles

### Ubiquitous Language
Each domain maintains its own glossary. Terms are not reused across domains unless they appear in the shared kernel with an explicit mapping.

### Bounded Contexts
Each domain package is a bounded context. The boundary is enforced structurally:

- No domain may import from another domain's `app/`, `domain/`, or `infra/` layers
- Cross-domain data access is allowed only via the domain's public `contracts/` interface (Python Protocol classes or dataclasses)
- Cross-domain reads that require joining data should use read models or query services exposed via the contracts layer
- `import-linter` rules in `pyproject.toml` are a hard CI gate

### Aggregate Roots
Each domain defines one or more aggregate roots. Persistence is always through the aggregate root — never by directly persisting child entities. Aggregate IDs are UUID v7 (time-sortable).

### Value Objects
Immutable, validated value objects (frozen Pydantic models or dataclasses) represent domain primitives: Money, Email, PhoneNumber, LocalisedString, etc.

### Domain Services
Logic that spans multiple aggregates within the same domain lives in a domain service. Cross-domain orchestration lives in an application service and uses contracts only.

### Repository Pattern
Each aggregate root has exactly one repository interface in the domain layer and one SQLAlchemy-backed implementation in the infra layer. Tests use in-memory fakes implementing the same interface.

---

## 5. Domain Event System

### Overview

Domain events are the **only** mechanism for cross-domain side effects. They are:

1. Written to an **outbox table** in the same database transaction as the aggregate mutation
2. Relayed asynchronously by a background worker to **Redis Streams**
3. Consumed by subscriber handlers in the same or other domains
4. Tracked in an **inbox / processing log** table per subscriber to enable idempotent retries

### Outbox Pattern (Publisher Side)

```
+------------------------------------------------------+
|  Application Service (Unit of Work)                  |
|                                                      |
|  1. Load aggregate                                   |
|  2. Execute command -> aggregate raises domain events |
|  3. Persist aggregate state        +                 |
|  4. INSERT into outbox table       | same TX         |
|  5. COMMIT                         +                 |
+------------------------------------------------------+
                       |
         +-------------v--------------+
         |  Outbox Relay Worker        |
         |                             |
         |  SELECT ... FOR UPDATE SKIP |
         |  LOCKED from outbox         |
         |  PUBLISH to Redis Stream    |
         |  Mark outbox row relayed    |
         +-----------------------------+
```

**Outbox table schema (per domain schema):**

```sql
CREATE TABLE {domain}.outbox (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    aggregate_type  TEXT NOT NULL,
    aggregate_id    UUID NOT NULL,
    event_type      TEXT NOT NULL,
    payload         JSONB NOT NULL,
    metadata        JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    relayed_at      TIMESTAMPTZ,
    retry_count     INT NOT NULL DEFAULT 0,
    last_error      TEXT
);

CREATE INDEX ON {domain}.outbox (relayed_at, created_at)
    WHERE relayed_at IS NULL;
```

### Inbox Pattern (Subscriber Side)

```sql
CREATE TABLE {domain}.inbox (
    id              UUID PRIMARY KEY,   -- same as outbox event id
    event_type      TEXT NOT NULL,
    payload         JSONB NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',  -- pending | processed | failed | dead
    received_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at    TIMESTAMPTZ,
    retry_count     INT NOT NULL DEFAULT 0,
    next_retry_at   TIMESTAMPTZ,
    last_error      TEXT
);
```

Processing is idempotent: if an event ID already exists with status `processed`, the handler is skipped.

### Event Contract

```python
# shared_kernel/events.py
@dataclass(frozen=True)
class DomainEvent:
    event_id: UUID          # UUIDv7
    event_type: str         # "order.placed", "user.registered"
    aggregate_id: UUID
    aggregate_type: str
    occurred_at: datetime
    payload: dict
    schema_version: int = 1
```

### Retry Policy

| Attempt | Delay  |
|---------|--------|
| 1       | 5s     |
| 2       | 30s    |
| 3       | 2m     |
| 4       | 10m    |
| 5       | 1h     |
| 6+      | Dead-letter (`status = dead`) |

---

## 6. Project Structure

Each test file lives in the **same folder** as the file it tests, named `test_{module}.py`. No separate `tests/` subdirectory exists inside a domain. Only end-to-end tests that exercise the full HTTP stack are placed in a global `tests/e2e/` directory.

```
project-root/
├── pyproject.toml
├── uv.lock
├── .env                            # local dev only — never committed
├── .env.example                    # committed template
├── docker-compose.yml
│
├── src/
│   ├── main.py
│   ├── settings.py                 # pydantic-settings; loads .env automatically
│   ├── conftest.py                 # shared pytest fixtures (db, redis, storage, client)
│   │
│   ├── shared_kernel/
│   │   ├── domain/
│   │   │   ├── events.py
│   │   │   ├── test_events.py
│   │   │   ├── value_objects.py
│   │   │   ├── test_value_objects.py
│   │   │   └── exceptions.py
│   │   ├── infra/
│   │   │   ├── db.py
│   │   │   ├── redis.py
│   │   │   ├── outbox.py
│   │   │   ├── test_outbox.py
│   │   │   ├── inbox.py
│   │   │   ├── test_inbox.py
│   │   │   ├── uow.py
│   │   │   ├── storage.py          # StorageClient (MinIO / AWS S3)
│   │   │   └── test_storage.py
│   │   ├── i18n/
│   │   │   ├── translator.py
│   │   │   ├── test_translator.py
│   │   │   ├── middleware.py
│   │   │   └── locales/
│   │   │       ├── en/LC_MESSAGES/messages.po
│   │   │       ├── zh-Hans/LC_MESSAGES/messages.po
│   │   │       └── zh-Hant/LC_MESSAGES/messages.po
│   │   └── utils/
│   │       ├── pagination.py
│   │       ├── test_pagination.py
│   │       └── datetime.py
│   │
│   ├── domains/
│   │   └── users/                  # representative domain; all others follow same shape
│   │       ├── contracts/
│   │       │   ├── __init__.py     # UserSummary, UserQueryService Protocol
│   │       │   ├── queries.py
│   │       │   └── events.py
│   │       ├── domain/
│   │       │   ├── model.py        # User aggregate root
│   │       │   ├── test_model.py   # unit: pure aggregate logic, no I/O
│   │       │   ├── value_objects.py
│   │       │   ├── test_value_objects.py
│   │       │   ├── events.py
│   │       │   ├── exceptions.py
│   │       │   └── repository.py   # AbstractUserRepository (Protocol)
│   │       ├── app/
│   │       │   ├── commands.py
│   │       │   ├── queries.py
│   │       │   ├── handlers.py
│   │       │   ├── test_handlers.py    # unit: fakes for repo + UoW
│   │       │   ├── query_handlers.py
│   │       │   └── test_query_handlers.py
│   │       ├── infra/
│   │       │   ├── orm.py
│   │       │   ├── repository.py
│   │       │   ├── test_repository.py  # integration: real Postgres via testcontainers
│   │       │   ├── event_handlers.py
│   │       │   └── test_event_handlers.py  # integration: real Redis via testcontainers
│   │       ├── api/
│   │       │   └── v1/
│   │       │       ├── router.py
│   │       │       ├── schemas.py
│   │       │       ├── test_router.py  # integration: httpx AsyncClient against live app
│   │       │       └── deps.py
│   │       └── migrations/
│   │           ├── env.py
│   │           └── versions/
│   │
│   └── infrastructure/
│       ├── auth/
│       │   ├── session.py
│       │   ├── test_session.py
│       │   ├── middleware.py
│       │   ├── password.py
│       │   ├── test_password.py
│       │   └── dependencies.py
│       ├── gateway/
│       │   ├── request_id.py
│       │   ├── test_request_id.py
│       │   ├── validation_handler.py
│       │   ├── test_validation_handler.py
│       │   └── security_headers.py
│       ├── logging/
│       │   ├── config.py
│       │   └── middleware.py
│       └── telemetry/
│           ├── otel.py
│           ├── crash_reporter.py
│           ├── test_crash_reporter.py
│           └── metrics.py
│
└── tests/
    └── e2e/                        # full HTTP stack tests only
        ├── conftest.py
        ├── test_auth_flow.py
        └── test_order_flow.py
```

---

## 7. Technology Stack

### Core

| Concern | Package | Notes |
|---|---|---|
| Web framework | `fastapi >= 0.115` | ASGI; async-first |
| ASGI server | `uvicorn[standard]` | `gunicorn` for multi-worker production |
| ORM | `sqlalchemy >= 2.0` | Async engine via `asyncpg` |
| Migrations | `alembic` | One env per domain schema |
| Settings | `pydantic-settings` | Auto-loads `.env`; full validation |
| Password hashing | `passlib[bcrypt]` | — |
| Package manager | `uv` | Lock file, venvs, scripts |

### Data Layer

| Concern | Package | Notes |
|---|---|---|
| PostgreSQL driver | `asyncpg` | SQLAlchemy async backend |
| Redis client | `redis[asyncio] >= 5` | Sessions, Streams, cache |
| S3 / Object storage | `aiobotocore` + `boto3` | MinIO locally, S3 in prod |

### Observability

| Concern | Package | Notes |
|---|---|---|
| Structured logging | `structlog` | JSON prod / coloured console dev |
| Request+Trace ID injection | `asgi-correlation-id` + custom OTEL processor | See §10 |
| Tracing | `opentelemetry-sdk`, `opentelemetry-api` | — |
| HTTP auto-instrumentation | `opentelemetry-instrumentation-fastapi` | — |
| SQL auto-instrumentation | `opentelemetry-instrumentation-sqlalchemy` | — |
| Redis auto-instrumentation | `opentelemetry-instrumentation-redis` | — |
| httpx auto-instrumentation | `opentelemetry-instrumentation-httpx` | — |
| Logging bridge | `opentelemetry-instrumentation-logging` | stdlib log records carry trace context |
| S3 / MinIO instrumentation | Manual spans in `StorageClient` wrapper | See §14 |
| Metrics | `opentelemetry-exporter-prometheus` | Scrape at `/metrics` |
| Crash reporting | `CrashReporter` (OTEL span events) | No Sentry — see §10.5 |
| OTEL export | `opentelemetry-exporter-otlp-proto-grpc` | To collector / Grafana Tempo |

### Security

| Concern | Package | Notes |
|---|---|---|
| Security headers | `secure` | HSTS, CSP, X-Frame-Options |
| CORS | FastAPI `CORSMiddleware` | Strict allow-list |
| Request ID | `asgi-correlation-id` | Generates + propagates `X-Request-ID` |
| Session cookies | `itsdangerous` (signed) + Redis store | See §11 |

### i18n

| Concern | Package | Notes |
|---|---|---|
| Message catalogue | `babel` | `.po`/`.mo` files, `pybabel` CLI |
| Runtime translation | stdlib `gettext` | `get_translator(locale)` helper |
| Locale detection | Custom middleware | `Accept-Language` → session → default |

### Testing

| Concern | Package | Notes |
|---|---|---|
| Test runner | `pytest` + `pytest-asyncio` | `asyncio_mode = auto` |
| DB fixtures | `testcontainers[postgres,redis,minio]` | Real infra in CI |
| Factories | `factory_boy` | — |
| Coverage | `pytest-cov` | Fail < 80% |
| Linting | `ruff` | — |
| Type checking | `mypy --strict` | CI gate |
| Import boundaries | `import-linter` | CI gate |

---

## 8. Service Boundaries & Contracts

The import rule is enforced by `import-linter`:

> A domain may only depend on another domain's `contracts/` package — never its `domain/`, `app/`, or `infra/` packages.

**Contract interface example:**

```python
# app/modules/users/contracts/__init__.py
from dataclasses import dataclass
from uuid import UUID
from typing import Protocol, Optional

@dataclass(frozen=True)
class UserSummary:
    id: UUID
    email: str
    display_name: str
    is_active: bool

class UserQueryService(Protocol):
    async def get_by_id(self, user_id: UUID) -> Optional[UserSummary]: ...
    async def exists(self, user_id: UUID) -> bool: ...
```

---

## 9. Database Design

### Schema Isolation

```
postgres: app_db
  ├── schema: users
  │     ├── users
  │     ├── outbox
  │     └── inbox
  ├── schema: orders
  │     ├── orders, order_items
  │     ├── outbox
  │     └── inbox
  └── schema: shared
        ├── idempotency_keys
        └── sessions             (fallback if Redis is unavailable)
```

No cross-schema JOINs in application code. Denormalise into read models where cross-domain queries are needed.

### Multilingual DB Content

For entities with translatable text content (product names, category labels, notification templates, etc.), translations are stored in a companion table:

```sql
-- Language-neutral data
CREATE TABLE products.products (
    id          UUID PRIMARY KEY,
    sku         TEXT NOT NULL UNIQUE,
    price       NUMERIC(12,2) NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per language per entity
CREATE TABLE products.product_translations (
    product_id  UUID NOT NULL REFERENCES products.products(id) ON DELETE CASCADE,
    locale      TEXT NOT NULL,   -- BCP 47: 'en', 'zh-Hans', 'fr'
    name        TEXT NOT NULL,
    description TEXT,
    PRIMARY KEY (product_id, locale)
);
```

The repository layer accepts a `locale: str` parameter and JOINs the translation table, falling back to the default locale (`en`) when a translation is absent.

### Alembic Setup

Each domain has its own `migrations/` folder. A top-level `scripts/migrate.py` iterates all domains and runs pending migrations.

`env.py` pattern per domain:

```python
from app.modules.users.infra.orm import metadata as users_metadata

target_metadata = users_metadata


def run_migrations_online():
    with engine.connect() as connection:
        connection.execute(text("SET search_path TO users"))
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
```

### Connection Management

- Single async SQLAlchemy engine per process; `pool_pre_ping=True`
- Per-request session via `async_sessionmaker` + FastAPI dependency
- `NullPool` for Alembic migration runs

---

## 10. Observability

### 10.1 Request ID Generation (Gateway Layer)

`X-Request-ID` is generated **before any business logic runs**, as the outermost middleware.

`CorrelationIdMiddleware` (from `asgi-correlation-id`):
1. Reads incoming `X-Request-ID` header if trusted (internal proxy)
2. Generates a new UUID4 if absent
3. Stores in a `ContextVar` accessible throughout the request lifecycle
4. Appends `X-Request-ID` to the response headers

**Middleware registration order in `main.py` (outermost → innermost):**

```python
app.add_middleware(CorrelationIdMiddleware)          # 1st — generates request ID
app.add_middleware(OTELTracingMiddleware)             # 2nd — starts root span
app.add_middleware(LoggingContextMiddleware)          # 3rd — binds IDs into structlog ctx
app.add_middleware(SessionAuthMiddleware)             # 4th — attaches user to request.state
app.add_middleware(LocaleMiddleware)                  # 5th — resolves locale
app.add_middleware(SecurityHeadersMiddleware)         # 6th
app.add_middleware(CORSMiddleware, ...)               # 7th
```

### 10.2 Structured Logging with Request ID + Trace ID

Every log record automatically carries `request_id`, `trace_id`, `span_id`, `timestamp`, `level`, `logger`, `domain`, `service_version`, and `env`.

**Processor chain:**

```python
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,   # request_id bound here
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        inject_otel_context,                        # adds trace_id + span_id
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer(),        # prod
        # structlog.dev.ConsoleRenderer(),          # dev
    ],
)
```

`inject_otel_context` processor:

```python
from opentelemetry import trace

def inject_otel_context(logger, method, event_dict):
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if ctx.is_valid:
        event_dict["trace_id"] = format(ctx.trace_id, "032x")
        event_dict["span_id"]  = format(ctx.span_id,  "016x")
    return event_dict
```

`request_id` is bound to the structlog context in `LoggingContextMiddleware`:

```python
from asgi_correlation_id import correlation_id
import structlog.contextvars as ctx_vars

class LoggingContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        ctx_vars.clear_contextvars()
        ctx_vars.bind_contextvars(request_id=correlation_id.get())
        return await call_next(request)
```

**Log sinks** (via stdlib `logging` handler chain):

| Sink | When active |
|---|---|
| stdout JSON | always |
| Rotating file | `LOG_FILE_PATH` set |
| External drain | `LOG_DRAIN_URL` set |

### 10.3 Distributed Tracing

Auto-instrumentation covers all I/O layers:

| Layer | Package |
|---|---|
| FastAPI HTTP | `opentelemetry-instrumentation-fastapi` |
| SQLAlchemy queries | `opentelemetry-instrumentation-sqlalchemy` |
| Redis commands | `opentelemetry-instrumentation-redis` |
| httpx outbound | `opentelemetry-instrumentation-httpx` |
| stdlib logging | `opentelemetry-instrumentation-logging` |
| S3 / MinIO | Manual spans in `StorageClient` (see §14) |
| Outbox relay worker | Manual span per batch + per event |
| Inbox consumer | Manual span per event |

Custom business spans are added in application service handlers.

### 10.4 Metrics (OpenTelemetry Metrics API)

`GET /metrics` exposes Prometheus-format metrics via `opentelemetry-exporter-prometheus`.

| Metric | Type | Labels |
|---|---|---|
| `http.server.request.duration` | Histogram | method, route, status_code |
| `http.server.active_requests` | UpDownCounter | method, route |
| `db.pool.checked_out` | ObservableGauge | — |
| `events.outbox.pending` | ObservableGauge | domain |
| `events.published.total` | Counter | domain, event_type |
| `events.processed.total` | Counter | domain, event_type, status |
| `events.inbox.retry_total` | Counter | domain, event_type |
| `storage.upload.duration` | Histogram | bucket |
| `session.active` | ObservableGauge | — |
| `errors.unhandled.total` | Counter | domain, exception_type |

### 10.5 Crash Reporting (OTEL-Native, No Sentry)

Unhandled exceptions are captured as OTEL span events with full stack traces. A global FastAPI exception handler calls `CrashReporter.record()` before returning error responses.

```python
# app/infrastructure/telemetry/crash_reporter.py
from opentelemetry import trace, metrics
from opentelemetry.trace import StatusCode

_meter = metrics.get_meter(__name__)
_error_counter = _meter.create_counter("errors.unhandled.total")

class CrashReporter:
    def record(self, exc: Exception, extra: dict | None = None) -> None:
        span = trace.get_current_span()
        span.record_exception(exc)                        # full stack trace in span
        span.set_status(StatusCode.ERROR, str(exc))
        if extra:
            for k, v in extra.items():
                span.set_attribute(f"error.extra.{k}", str(v))
        _error_counter.add(1, {
            "exception.type": type(exc).__name__,
            "domain": (extra or {}).get("domain", "unknown"),
        })
```

All unhandled exceptions therefore appear in the trace backend (Jaeger, Grafana Tempo, etc.) as failed spans with full stack traces, searchable by exception type and domain — equivalent in practice to what Sentry provides, without any external dependency.

### 10.6 Health Checks

```
GET /health/live   -> 200 always (liveness probe)
GET /health/ready  -> 200 if Postgres + Redis + MinIO are reachable
GET /metrics       -> Prometheus text (OTEL Prometheus exporter)
```

---

## 11. Security & Authentication

### Session-Cookie Authentication

Authentication uses **server-side sessions backed by Redis**, with a signed HTTP-only cookie carrying the session ID. No JWTs are issued.

**Login flow:**

```
1. POST /api/v1/auth/login  { email, password }
   -> verify credentials (bcrypt)
   -> generate session_id (UUID4)
   -> store in Redis:  session:{id} -> { user_id, roles, locale, ... }  TTL = SESSION_TTL
   -> Set-Cookie: session_id=<HMAC-signed(session_id)>; HttpOnly; Secure; SameSite=Lax
   -> 200 { data: { user: UserSummary } }

2. Subsequent requests
   -> Cookie: session_id=<signed>
   -> SessionAuthMiddleware: verify HMAC signature -> Redis lookup -> bind to request.state

3. POST /api/v1/auth/logout
   -> DEL session:{id} from Redis
   -> Set-Cookie: session_id=; Max-Age=0
```

**Cookie properties:**

| Property | Value | Reason |
|---|---|---|
| `HttpOnly` | `true` | Prevents JS access |
| `Secure` | `true` (prod) | HTTPS only |
| `SameSite` | `Lax` | CSRF protection for standard browser flows |
| `Path` | `/` | Full site scope |
| Signing | `itsdangerous.TimestampSigner` | Detects tampering without DB lookup |

**Session Redis schema:**

```
Key:   session:{session_id}
Value: JSON { user_id, email, roles, locale, ip, ua, created_at, last_seen_at }
TTL:   SESSION_TTL seconds (sliding: refreshed on each authenticated request)
```

**FastAPI dependencies:**

```python
async def require_auth(request: Request) -> SessionData:
    session = request.state.session
    if session is None:
        raise HTTPException(401)
    return session

def require_role(role: str) -> Callable:
    async def _inner(session: SessionData = Depends(require_auth)) -> SessionData:
        if role not in session.roles:
            raise HTTPException(403)
        return session
    return _inner
```

### CSRF Protection

For state-mutating endpoints (`POST`, `PUT`, `PATCH`, `DELETE`) a **Double Submit Cookie** pattern is used:

- On login a readable (non-HttpOnly) cookie `csrf_token=<random>` is set alongside the session cookie
- The client echoes this value as an `X-CSRF-Token` request header
- `SessionAuthMiddleware` validates `cookie value == header value` before processing

### Security Headers

```
Strict-Transport-Security: max-age=63072000; includeSubDomains
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Content-Security-Policy: default-src 'none'; frame-ancestors 'none'
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: geolocation=(), microphone=()
```

---

## 12. API Design Standards

### Versioning

All routes: `/api/v{n}/{domain}/...`

### Response Envelope

**Success:**
```json
{
  "data": { ... },
  "meta": {
    "request_id": "01HX...",
    "timestamp": "2026-03-12T10:00:00Z",
    "locale": "zh-Hans"
  }
}
```

**Error:**
```json
{
  "error": {
    "code": "USER_NOT_FOUND",
    "message": "用户不存在"
  },
  "meta": {
    "request_id": "01HX...",
    "timestamp": "2026-03-12T10:00:00Z"
  }
}
```

### Validation Errors — HTTP 422

Pydantic validation errors are caught and reformatted by a custom exception handler. Each field path maps to a stable, i18n-compatible error key.

**Response shape:**
```json
HTTP 422
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed",
    "fields": {
      "email": "validation.email.invalid",
      "address.postal_code": "validation.postal_code.format",
      "items[0].quantity": "validation.integer.min"
    }
  },
  "meta": { "request_id": "...", "timestamp": "..." }
}
```

Rules:
- Field paths use dot-notation for nested objects, `[n]` for list indices; `body` prefix is stripped
- Values are always **stable dot-notation error keys** — never raw Pydantic messages — so clients can translate them independently
- If the request includes `X-Localise-Errors: true`, the server resolves each key to a human-readable string in the current request locale and adds a parallel `messages` map

**Handler implementation:**

```python
# app/infrastructure/gateway/validation_handler.py
from fastapi.exceptions import RequestValidationError
from fastapi.responses import ORJSONResponse

def pydantic_loc_to_path(loc: tuple) -> str:
    parts = []
    for part in loc:
        if isinstance(part, int):
            if parts:
                parts[-1] += f"[{part}]"
        elif part != "body":
            parts.append(str(part))
    return ".".join(parts)

PYDANTIC_TYPE_TO_KEY: dict[str, str] = {
    "value_error.email":        "validation.email.invalid",
    "value_error.missing":      "validation.required",
    "value_error.any_str.max_length": "validation.string.max_length",
    "type_error.integer":       "validation.integer.type",
    "value_error.number.not_ge":"validation.integer.min",
    # extend as needed
}

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    fields = {
        pydantic_loc_to_path(err["loc"]): PYDANTIC_TYPE_TO_KEY.get(
            err["type"], f"validation.{err['type'].replace('.', '_')}"
        )
        for err in exc.errors()
    }
    return ORJSONResponse(
        status_code=422,
        content={
            "error": {"code": "VALIDATION_ERROR", "message": "Request validation failed", "fields": fields},
            "meta": build_meta(request),
        },
    )
```

### Pagination

List endpoints support offset (`?page`, `?page_size`) and cursor (`?cursor`, `?limit`) modes with corresponding `meta.pagination` fields.

### Idempotency

`Idempotency-Key: <uuid>` header on mutating financial/one-time operations. Keys stored in `shared.idempotency_keys` with 24h TTL.

### OpenAPI

FastAPI generates OpenAPI 3.1 at `/docs` and `/redoc`. All schemas include examples and are tagged by domain.

---

## 13. Internationalisation (i18n)

### Scope

| Concern | Mechanism |
|---|---|
| API error + system messages | `babel` `.po`/`.mo` catalogues |
| Validation error messages | Same catalogue; keys resolved on request |
| Database-stored content | Translation companion tables (§9) |

### Locale Detection

`LocaleMiddleware` resolves locale per request (priority order):

1. `?lang=zh-Hans` query parameter
2. `locale` field in the authenticated session
3. `Accept-Language` request header (first supported locale)
4. Application default (`DEFAULT_LOCALE`, typically `en`)

Resolved locale is stored in `request.state.locale`.

### Message Catalogue

```python
from shared_kernel.i18n.translator import gettext as _

raise DomainError(_("errors.user.not_found"))
```

Babel workflow:

```bash
pybabel extract -F babel.cfg -o app/shared_kernel/i18n/messages.pot app/
pybabel init    -i messages.pot -d app/shared_kernel/i18n/locales -l zh_Hans
pybabel compile -d app/shared_kernel/i18n/locales
```

### Error Key Scheme

```
errors.user.not_found
errors.user.email_taken
errors.auth.invalid_credentials
errors.auth.session_expired
validation.email.invalid
validation.integer.min
validation.string.max_length
```

### Supported Locales (initial)

`en` (default), `zh-Hans`, `zh-Hant`. Additional locales are added by creating `.po` files and compiling.

---

## 14. Object Storage — MinIO / S3

### Overview

All file storage goes through a single `StorageClient` abstraction in `shared_kernel/infra/storage.py`. Development uses **MinIO**; production points to **AWS S3** by changing four environment variables — no code changes required.

### StorageClient Interface

```python
# app/shared_kernel/infra/storage.py
from typing import Protocol, BinaryIO

class StorageClient(Protocol):
    async def upload(
        self,
        bucket: str,
        key: str,
        data: BinaryIO | bytes,
        content_type: str = "application/octet-stream",
        metadata: dict | None = None,
    ) -> str:
        """Upload object; return pre-signed GET URL."""
        ...

    async def download_url(self, bucket: str, key: str, expires_in: int = 3600) -> str:
        """Return a pre-signed GET URL."""
        ...

    async def delete(self, bucket: str, key: str) -> None: ...
    async def exists(self, bucket: str, key: str) -> bool: ...
```

The concrete implementation uses `aiobotocore` and is injected via FastAPI `Depends`.

### Instrumentation

All calls are wrapped in manual OTEL spans:

```python
with tracer.start_as_current_span("storage.upload") as span:
    span.set_attribute("storage.bucket", bucket)
    span.set_attribute("storage.key", key)
    span.set_attribute("storage.content_type", content_type)
    result = await _s3_client.put_object(...)
    span.set_attribute("storage.bytes", len(data))
# duration also recorded to storage.upload.duration histogram
```

### Bucket Naming

```
{env}-{domain}-{purpose}
e.g.:  prod-users-avatars
       prod-orders-invoices
       dev-products-images
```

### MinIO `docker-compose` Service

```yaml
minio:
  image: minio/minio:latest
  command: server /data --console-address ":9001"
  ports:
    - "9000:9000"   # S3 API
    - "9001:9001"   # Web console
  environment:
    MINIO_ROOT_USER: minioadmin
    MINIO_ROOT_PASSWORD: minioadmin
  volumes:
    - minio_data:/data
```

Buckets are auto-created by a startup lifespan task using `aiobotocore`.

---

## 15. Configuration & Environment

`pydantic-settings` loads configuration from environment variables. In development it also auto-loads `.env` via `model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")`. In production no `.env` file is present; variables are injected by the runtime environment.

**`.env.example` (committed to VCS):**

```dotenv
# Application
APP_ENV=development
APP_VERSION=0.1.0
DEBUG=true
DEFAULT_LOCALE=en
ALLOWED_LOCALES=en,zh-Hans,zh-Hant

# Database
DATABASE_URL=postgresql+asyncpg://app:app@localhost:5432/app_db
DATABASE_POOL_SIZE=10
DATABASE_MAX_OVERFLOW=20

# Redis
REDIS_URL=redis://localhost:6379/0

# Session
SESSION_SECRET_KEY=change-me-use-32-random-bytes
SESSION_TTL=86400
SESSION_COOKIE_NAME=session_id
SESSION_COOKIE_SECURE=false
SESSION_COOKIE_SAMESITE=lax
CSRF_ENABLED=true

# Object Storage (MinIO dev / S3 prod)
STORAGE_ENDPOINT_URL=http://localhost:9000
STORAGE_ACCESS_KEY_ID=minioadmin
STORAGE_SECRET_ACCESS_KEY=minioadmin
STORAGE_REGION=us-east-1
STORAGE_BUCKET_PREFIX=dev

# Observability
LOG_LEVEL=INFO
LOG_FORMAT=console
LOG_FILE_PATH=
LOG_DRAIN_URL=
OTEL_SERVICE_NAME=app-backend
OTEL_SERVICE_VERSION=0.1.0
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
OTEL_EXPORTER_OTLP_PROTOCOL=grpc
OTEL_TRACES_SAMPLER=parentbased_always_on
OTEL_TRACES_SAMPLER_ARG=1.0

# Security
ALLOWED_ORIGINS=http://localhost:3000
```

**Production overrides:** `APP_ENV=production`, `DEBUG=false`, `SESSION_COOKIE_SECURE=true`, `LOG_FORMAT=json`, `STORAGE_ENDPOINT_URL` unset (AWS S3 default), `OTEL_TRACES_SAMPLER_ARG=0.1` (10% sampling).

---

## 16. Migration Strategy

```bash
# Migrate all modules
uv run python scripts/migrate.py

# Migrate one domain
uv run python scripts/migrate.py --domain users

# Generate new migration
uv run alembic -c app/modules/users/migrations/alembic.ini revision --autogenerate -m "add_phone"
```

### Zero-Downtime Guidelines

- Add columns nullable first; backfill; add NOT NULL in a later migration
- Never rename in one step — add, dual-write, migrate reads, drop
- `CREATE INDEX CONCURRENTLY` via `op.execute`
- Every migration must implement `downgrade()`

---

## 17. Testing Strategy

### Co-location Rule

Each test file lives in the **same folder** as the module it tests, named `test_{module}.py`. There are no separate `tests/` subdirectories inside domains or infra packages. Only e2e tests that span the full HTTP stack are global.

```
# Source file and its test always sit together:
src/domains/users/domain/model.py
src/domains/users/domain/test_model.py

src/domains/users/app/handlers.py
src/domains/users/app/test_handlers.py

src/domains/users/infra/repository.py
src/domains/users/infra/test_repository.py

src/domains/users/api/v1/router.py
src/domains/users/api/v1/test_router.py

# Global e2e only:
tests/e2e/test_auth_flow.py
tests/e2e/test_order_flow.py
```

### Test Pyramid

| Layer | Example location | Infra | What is tested |
|---|---|---|---|
| Unit | `domain/test_model.py`, `app/test_handlers.py` | None | Aggregates, value objects, handlers with in-memory fakes |
| Integration | `infra/test_repository.py`, `infra/test_event_handlers.py` | Real (testcontainers) | Repositories, event relay, inbox processing |
| API integration | `api/v1/test_router.py` | Real (testcontainers) | Route logic, auth, 422 shapes, i18n headers |
| E2E | `tests/e2e/` | Real (testcontainers) | Full cross-domain HTTP flows, file upload, event propagation |

### Pytest Configuration

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["src", "tests"]   # discovers co-located tests under app/
addopts = "--cov=src --cov-report=term-missing --cov-fail-under=80"
```

---

## 18. Non-Functional Requirements

| Requirement | Target |
|---|---|
| API p99 latency (read) | < 100ms |
| API p99 latency (write) | < 200ms |
| Event relay lag (outbox → Redis) | < 5s under normal load |
| Event retry window | Max 1h before dead-letter |
| Uptime | 99.9% |
| Test coverage | ≥ 80% |
| Cold start | < 5s |
| Max memory per worker | < 512MB |
| OTEL trace sampling | 100% dev; 10% prod (configurable) |

---

## 19. Package Manifest

```toml
[project]
name = "app-backend"
requires-python = ">=3.12"
dependencies = [
    # Web
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "gunicorn>=22",
    "python-multipart>=0.0.9",
    "orjson>=3.10",

    # DB
    "sqlalchemy>=2.0",
    "asyncpg>=0.29",
    "alembic>=1.13",

    # Settings
    "pydantic-settings>=2.3",
    "pydantic[email]>=2.7",

    # Auth / session
    "passlib[bcrypt]>=1.7",
    "itsdangerous>=2.1",

    # Redis
    "redis[asyncio]>=5.0",

    # Object storage
    "aiobotocore>=2.13",
    "boto3>=1.34",

    # HTTP client
    "httpx>=0.27",

    # Reliability
    "tenacity>=8.3",
    "anyio>=4",

    # Security
    "secure>=0.3",
    "asgi-correlation-id>=4",

    # i18n
    "babel>=2.14",

    # Utilities
    "uuid7>=0.1",

    # Observability
    "structlog>=24",
    "opentelemetry-sdk>=1.25",
    "opentelemetry-api>=1.25",
    "opentelemetry-instrumentation-fastapi>=0.46b0",
    "opentelemetry-instrumentation-sqlalchemy>=0.46b0",
    "opentelemetry-instrumentation-redis>=0.46b0",
    "opentelemetry-instrumentation-httpx>=0.46b0",
    "opentelemetry-instrumentation-logging>=0.46b0",
    "opentelemetry-exporter-otlp-proto-grpc>=1.25",
    "opentelemetry-exporter-prometheus>=0.46b0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8",
    "pytest-asyncio>=0.23",
    "pytest-cov>=5",
    "factory-boy>=3.3",
    "testcontainers[postgres,redis,minio]>=4",
    "httpx>=0.27",
    "ruff>=0.4",
    "mypy>=1.10",
    "pre-commit>=3.7",
    "import-linter>=2.1",
    "pip-audit>=2.7",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["src", "tests"]
addopts = "--cov=src --cov-report=term-missing --cov-fail-under=80"

[tool.mypy]
strict = true
plugins = ["pydantic.mypy"]

[tool.ruff]
line-length = 100
target-version = "py312"
select = ["E", "F", "I", "UP", "B", "SIM", "TCH"]

[tool.importlinter]
root_packages = ["src"]

[[tool.importlinter.contracts]]
name = "No cross-domain internal imports"
type = "forbidden"
source_modules = ["src.domains.users"]
forbidden_modules = [
    "src.domains.orders.domain",
    "src.domains.orders.app",
    "src.domains.orders.infra",
]
```

---

## 20. Development Conventions

### Naming

- Files: `snake_case`
- Classes: `PascalCase`
- Domain events: past-tense noun phrases — `UserRegistered`, `OrderPlaced`
- Commands: imperative verb phrases — `RegisterUser`, `PlaceOrder`
- i18n error keys: dot-notation — `errors.user.not_found`, `validation.email.invalid`
- DB tables: `snake_case` plural; columns: `snake_case`
- S3 buckets: `{env}-{domain}-{purpose}`

### Commit Messages

[Conventional Commits](https://www.conventionalcommits.org/):
`feat(users): add email verification flow`

### Pull Request Gates (CI)

1. `ruff check` — zero warnings
2. `mypy --strict` — zero errors
3. `pytest --cov=src --cov-fail-under=80`
4. `lint-imports` — no cross-domain violations
5. `pip-audit` — no known vulnerabilities
6. `pybabel compile` — catalogues compile cleanly
7. Docker image builds successfully

### Local Development

```bash
# Bootstrap
uv sync --all-extras
pre-commit install

# Start all infrastructure
docker compose up -d          # Postgres, Redis, MinIO, OTEL Collector

# Run migrations
uv run python scripts/migrate.py

# Compile i18n
pybabel compile -d app/shared_kernel/i18n/locales

# Start dev server
uv run uvicorn app.main:app --reload --port 8000

# Run tests
uv run pytest
```

---

## 21. Open Questions

| # | Question | Owner | Due |
|---|---|---|---|
| 1 | Outbox relay: in-process asyncio task vs. separate sidecar process? In-process is simpler; separate is more resilient to app crashes. | Arch | Sprint 1 |
| 2 | Distributed Redis lock on outbox relay — needed to prevent duplicate publishing across multiple workers? | Infra | Sprint 1 |
| 3 | Retention policy for `processed` inbox rows — archive vs. hard delete after N days? | Data | Sprint 2 |
| 4 | Cross-domain read models: materialised projections vs. on-demand contract query service? | Arch | Sprint 2 |
| 5 | Soft deletes vs. hard deletes for aggregate roots — agree before first domain ships. | Arch | Sprint 1 |
| 6 | Session TTL sliding window: extend on every request, or only on explicit auth-touch events? | Auth | Sprint 1 |
| 7 | OTEL trace sampling in production: head-based (percentage) vs. tail-based (always sample errors + slow requests)? | Infra | Sprint 2 |
| 8 | MinIO bucket creation strategy: app lifespan task vs. Terraform/IaC — which is authoritative in prod? | Infra | Sprint 2 |
| 9 | Which locales are mandatory for launch, and who owns ongoing translations? | Product | Sprint 1 |

---

*End of Document*
