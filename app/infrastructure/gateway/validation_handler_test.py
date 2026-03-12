"""Unit tests for validation error handler."""

from app.infrastructure.gateway.validation_handler import _error_to_i18n_key, _loc_to_path


def test_loc_strips_body() -> None:
    assert _loc_to_path(("body", "email")) == "email"


def test_loc_nested() -> None:
    assert _loc_to_path(("body", "address", "city")) == "address.city"


def test_loc_list_index() -> None:
    assert _loc_to_path(("body", "items", 0, "name")) == "items[0].name"


def test_loc_no_body() -> None:
    assert _loc_to_path(("query", "page")) == "query.page"


def test_loc_empty() -> None:
    assert _loc_to_path(()) == ""


def test_error_key_missing() -> None:
    assert _error_to_i18n_key({"type": "missing"}) == "validation.required"


def test_error_key_string_too_long() -> None:
    assert _error_to_i18n_key({"type": "string_too_long"}) == "validation.string.max_length"


def test_error_key_unknown_falls_back() -> None:
    result = _error_to_i18n_key({"type": "custom_type"})
    assert result.startswith("validation.")
