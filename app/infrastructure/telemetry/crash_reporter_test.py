"""Unit tests for CrashReporter."""

from unittest.mock import MagicMock, patch

from app.infrastructure.telemetry.crash_reporter import CrashReporter


def test_record_calls_span_record_exception() -> None:
    mock_span = MagicMock()
    with patch("app.infrastructure.telemetry.crash_reporter.trace") as mock_trace:
        mock_trace.get_current_span.return_value = mock_span
        exc = ValueError("something broke")
        CrashReporter.record(exc)
        mock_span.record_exception.assert_called_once_with(exc)


def test_record_sets_error_status() -> None:
    mock_span = MagicMock()
    with patch("app.infrastructure.telemetry.crash_reporter.trace") as mock_trace:
        mock_trace.get_current_span.return_value = mock_span
        exc = RuntimeError("oops")
        CrashReporter.record(exc)
        mock_span.set_status.assert_called_once()


def test_record_with_extra_attributes() -> None:
    mock_span = MagicMock()
    with patch("app.infrastructure.telemetry.crash_reporter.trace") as mock_trace:
        mock_trace.get_current_span.return_value = mock_span
        exc = KeyError("missing")
        CrashReporter.record(exc, {"user_id": "u1", "action": "login"})
        call_kwargs = mock_span.set_attributes.call_args[0][0]
        assert call_kwargs["app.user_id"] == "u1"
        assert call_kwargs["app.action"] == "login"
