from __future__ import annotations

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Return the current UTC time as a timezone-aware datetime."""
    return datetime.now(tz=UTC)


def to_utc(dt: datetime) -> datetime:
    """Convert any datetime to UTC. Treats naive datetimes as UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def format_iso8601(dt: datetime) -> str:
    """Format a datetime as an ISO 8601 string in UTC."""
    return to_utc(dt).isoformat()


def parse_iso8601(s: str) -> datetime:
    """Parse an ISO 8601 string into a timezone-aware UTC datetime."""
    dt = datetime.fromisoformat(s)
    return to_utc(dt)
