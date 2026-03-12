"""Unit tests for Settings."""

import pytest
from pydantic import ValidationError

from app.settings import Settings


def test_default_settings_valid() -> None:
    s = Settings()
    assert s.app_env == "development"
    assert s.database_url.startswith("postgresql+asyncpg://")


def test_short_secret_key_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(session_secret_key="tooshort")


def test_non_asyncpg_url_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url="postgresql://app:app@localhost/db")


def test_comma_separated_origins() -> None:
    s = Settings(allowed_origins="http://localhost:3000,https://app.example.com")
    assert s.allowed_origins == ["http://localhost:3000", "https://app.example.com"]


def test_sampler_arg_out_of_range() -> None:
    with pytest.raises(ValidationError):
        Settings(otel_traces_sampler_arg=1.5)


def test_default_locale_must_be_in_allowed() -> None:
    with pytest.raises(ValidationError):
        Settings(default_locale="fr", allowed_locales=["en", "zh-Hans"])
