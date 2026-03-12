from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """Base class for all domain errors."""

    def __init__(
        self,
        message: str,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


class NotFoundError(DomainError):
    """Raised when a requested resource does not exist."""

    def __init__(
        self, message: str, code: str = "NOT_FOUND", details: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message, code=code, details=details)


class ValidationError(DomainError):
    """Raised when domain validation rules are violated."""

    def __init__(
        self,
        message: str,
        code: str = "VALIDATION_ERROR",
        field_errors: dict[str, Any] | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)
        self.field_errors = field_errors or {}


class ConflictError(DomainError):
    """Raised when an operation conflicts with existing state."""

    def __init__(
        self, message: str, code: str = "CONFLICT", details: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message, code=code, details=details)
