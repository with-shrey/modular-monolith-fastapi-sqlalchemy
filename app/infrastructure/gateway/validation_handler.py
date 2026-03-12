from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi.responses import JSONResponse

if TYPE_CHECKING:
    from fastapi import Request
    from fastapi.exceptions import RequestValidationError

# Stable i18n key mappings for Pydantic error types
_PYDANTIC_TO_I18N: dict[str, str] = {
    "value_error.email": "validation.email.invalid",
    "value_error.missing": "validation.required",
    "value_error.any_str.max_length": "validation.string.max_length",
    "value_error.number.not_ge": "validation.integer.min",
    "string_too_short": "validation.string.min_length",
    "string_too_long": "validation.string.max_length",
    "value_error": "validation.value_error",
    "missing": "validation.required",
    "int_parsing": "validation.integer.invalid",
    "float_parsing": "validation.number.invalid",
    "bool_parsing": "validation.boolean.invalid",
}


def _loc_to_path(loc: tuple[int | str, ...]) -> str:
    """Convert Pydantic location tuple to dot-notation path.

    Strips leading 'body' segment and uses [n] notation for list indices.
    """
    parts: list[str] = []
    for segment in loc:
        if segment == "body":
            continue
        if isinstance(segment, int):
            if parts:
                parts[-1] += f"[{segment}]"
            else:
                parts.append(f"[{segment}]")
        else:
            parts.append(str(segment))
    return ".".join(parts)


def _error_to_i18n_key(error: dict[str, Any]) -> str:
    err_type = error.get("type", "")
    return _PYDANTIC_TO_I18N.get(err_type, f"validation.{err_type}")


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return structured 422 with stable i18n error keys and dot-notation paths."""
    fields: dict[str, str] = {}
    for error in exc.errors():
        path = _loc_to_path(tuple(error.get("loc", ())))
        key = _error_to_i18n_key(error)
        if path:
            fields[path] = key

    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "fields": fields,
            }
        },
    )
