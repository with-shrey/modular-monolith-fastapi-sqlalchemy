from datetime import UTC, datetime, timedelta, timezone

from app.shared_kernel.utils.datetime import format_iso8601, parse_iso8601, to_utc, utcnow


def test_utcnow_is_aware() -> None:
    now = utcnow()
    assert now.tzinfo is not None
    assert now.tzinfo == UTC


def test_to_utc_naive_becomes_utc() -> None:
    naive = datetime(2024, 1, 15, 12, 0, 0)
    result = to_utc(naive)
    assert result.tzinfo == UTC
    assert result.year == 2024


def test_to_utc_converts_other_tz() -> None:
    est = timezone(timedelta(hours=-5))
    dt = datetime(2024, 1, 15, 7, 0, 0, tzinfo=est)
    result = to_utc(dt)
    assert result.hour == 12
    assert result.tzinfo == UTC


def test_format_iso8601_roundtrip() -> None:
    now = utcnow()
    formatted = format_iso8601(now)
    parsed = parse_iso8601(formatted)
    # Compare to millisecond precision
    assert abs((parsed - now).total_seconds()) < 0.001


def test_parse_iso8601_aware() -> None:
    result = parse_iso8601("2024-01-15T12:00:00+00:00")
    assert result.tzinfo is not None
    assert result.year == 2024
    assert result.month == 1
    assert result.day == 15
