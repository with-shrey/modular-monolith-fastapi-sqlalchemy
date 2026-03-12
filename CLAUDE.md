# Claude Code Instructions

Rules:
1. Whenever you make a decision about architecture, conventions, or patterns, update this file.
2. If you add a new dependency, document it here.
3. If you modify project structure, update the structure section.
4. Always propose a diff for CLAUDE.md when relevant.


## Task Master AI Instructions
**Import Task Master's development workflow commands and guidelines, treat as if import is in the main CLAUDE.md file.**
@./.taskmaster/CLAUDE.md

---

## Project Structure

### Overview

FastAPI modular monolith using Domain-Driven Design (DDD). All application code lives under `app/` at the project root.

```
flighit-api/
├── app/                         # All application code (importable as `app.*`)
│   ├── __init__.py
│   ├── main.py                  # FastAPI app factory (create_app)
│   ├── settings.py              # Pydantic-settings config (get_settings())
│   ├── conftest.py              # Shared pytest fixtures (requires_docker mark)
│   │
│   ├── shared_kernel/           # Cross-domain reusable primitives
│   │   ├── domain/              # DomainEvent, value objects (Money/Email/PhoneNumber), exceptions
│   │   ├── infra/               # db.py, uow.py, outbox.py, inbox.py, redis.py, storage.py
│   │   ├── i18n/                # Babel translator, LocaleMiddleware
│   │   └── utils/               # datetime helpers, pagination utilities
│   │
│   ├── modules/                 # Business domains (DDD bounded contexts)
│   │   └── users/
│   │       ├── domain/          # Pure domain: model.py, events.py, exceptions.py, repository.py
│   │       ├── app/             # Application layer: commands.py, handlers.py, queries.py
│   │       ├── contracts/       # Public API types shared with other domains
│   │       ├── infra/           # SQLAlchemy ORM, repository impl, event handlers
│   │       ├── api/v1/          # FastAPI router, schemas, deps
│   │       └── migrations/      # Alembic migrations (per-domain schema isolation)
│   │
│   └── infrastructure/          # Cross-cutting technical concerns
│       ├── auth/                # session.py, password.py, middleware.py, dependencies.py
│       ├── events/              # outbox_relay.py, inbox_consumer.py
│       ├── gateway/             # request_id.py, security_headers.py, validation_handler.py
│       ├── logging/             # structlog config.py, middleware.py
│       └── telemetry/           # otel.py, metrics.py, crash_reporter.py
│
├── scripts/
│   └── migrate.py               # Run Alembic migrations: `uv run python scripts/migrate.py`
├── tests/                       # Integration/e2e tests (separate from in-module unit tests)
├── pyproject.toml               # Dependencies, pytest config (pythonpath=["."])
├── docker-compose.yml           # postgres, redis, minio, otel-collector
├── otel-collector-config.yaml
└── .env.example                 # Copy to .env for local dev
```

### Import Conventions

All internal imports use the `app.` prefix:

```python
from app.settings import get_settings
from app.shared_kernel.domain import DomainEvent, Money
from app.shared_kernel.infra.db import create_engine
from app.shared_kernel.infra.uow import UnitOfWork
from app.modules.users.domain.model import User
from app.infrastructure.auth.session import SessionManager
```

**Never** use flat imports like `from shared_kernel...` or `from infrastructure...`.

### Test Layout

Unit tests live **alongside** the code they test (e.g., `app/domains/users/domain/test_model.py`).
Integration tests requiring Docker are in `app/**/test_*.py` but use:

```python
pytestmark = pytest.mark.skipif(not docker_available, reason="Docker daemon not available")
```

Run tests:
```bash
uv run pytest app                          # all tests (Docker tests auto-skipped if unavailable)
uv run pytest app -k "not docker"          # unit tests only
```

### Key Patterns

- **Settings**: `from app.settings import get_settings` — cached singleton via `@lru_cache`
- **UUID v7**: `from uuid_extensions import uuid7` (package name: `uuid_extensions`, not `uuid7`)
- **Password hashing**: direct `bcrypt` library, NOT passlib
- **Domain events**: factory functions returning `DomainEvent`, not subclasses
- **Database sessions**: always through `UnitOfWork` context manager
- **i18n**: Babel `.po`/`.mo` in `app/shared_kernel/i18n/locales/{en,zh_Hans,zh_Hant}/`
- **Migrations**: per-domain Alembic with isolated schemas (e.g., `users` schema)

### Development Commands

```bash
# Install
uv sync --extra dev

# Run server
uv run uvicorn app.main:app --reload

# Run migrations
uv run python scripts/migrate.py
uv run python scripts/migrate.py --domain users

# Tests
uv run pytest app -q

# Lint / format
uv run ruff check app --fix
uv run ruff format app

# Type check
uv run mypy app
```
