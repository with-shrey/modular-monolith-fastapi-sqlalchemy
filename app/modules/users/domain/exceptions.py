from __future__ import annotations

from app.shared_kernel.domain.exceptions import ConflictError, DomainError, NotFoundError


class UserNotFoundError(NotFoundError):
    code = "USER_NOT_FOUND"

    def __init__(self, user_id: str | None = None, email: str | None = None) -> None:
        detail = f"user_id={user_id}" if user_id else f"email={email}"
        super().__init__(
            f"User not found: {detail}",
            code=self.code,
            details={"user_id": user_id, "email": email},
        )


class EmailAlreadyTakenError(ConflictError):
    code = "EMAIL_ALREADY_TAKEN"

    def __init__(self, email: str):
        super().__init__(f"Email already in use: {email}", code=self.code, details={email: email})


class InvalidCredentialsError(DomainError):
    code = "INVALID_CREDENTIALS"

    def __init__(self) -> None:
        super().__init__("Invalid email or password", code=self.code)
