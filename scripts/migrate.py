#!/usr/bin/env python
"""Run Alembic migrations for all modules (or a specific one).

Usage:
    uv run python scripts/migrate.py              # all modules
    uv run python scripts/migrate.py --domain users
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow imports from project root (so `app.*` imports resolve)
sys.path.insert(0, str(Path(__file__).parent.parent))


DOMAIN_MIGRATIONS: dict[str, Path] = {
    "users": Path(__file__).parent.parent / "app" / "modules" / "users" / "migrations",
}


def run_domain(domain: str, migrations_dir: Path) -> None:
    from alembic import command
    from alembic.config import Config

    ini_path = migrations_dir / "alembic.ini"
    if not ini_path.exists():
        print(f"[SKIP] No alembic.ini for domain '{domain}' at {ini_path}")
        return

    print(f"[MIGRATE] Running migrations for domain: {domain}")
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(migrations_dir))
    command.upgrade(cfg, "head")
    print(f"[OK] {domain} migrations complete")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run domain Alembic migrations")
    parser.add_argument("--domain", help="Run migrations for a specific domain only")
    args = parser.parse_args()

    if args.domain:
        if args.domain not in DOMAIN_MIGRATIONS:
            print(f"Unknown domain: {args.domain}. Available: {list(DOMAIN_MIGRATIONS)}")
            sys.exit(1)
        run_domain(args.domain, DOMAIN_MIGRATIONS[args.domain])
    else:
        for domain, path in DOMAIN_MIGRATIONS.items():
            run_domain(domain, path)


if __name__ == "__main__":
    main()
