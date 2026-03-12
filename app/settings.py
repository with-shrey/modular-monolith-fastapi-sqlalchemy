from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Application
    app_env: str = "development"
    app_version: str = "0.1.0"
    debug: bool = False
    default_locale: str = "en"
    allowed_locales: list[str] = ["en", "zh-Hans", "zh-Hant"]

    # Database
    database_url: str = "postgresql+asyncpg://app:app@localhost:5432/app_db"
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Session
    session_secret_key: SecretStr = SecretStr("change-me-use-32-random-bytes-here!")
    session_ttl: int = 86400
    session_cookie_name: str = "session_id"
    session_cookie_secure: bool = False
    session_cookie_samesite: str = "lax"
    csrf_enabled: bool = False

    # Object Storage
    storage_endpoint_url: str | None = None
    storage_access_key_id: str = "minioadmin"
    storage_secret_access_key: str = "minioadmin"
    storage_region: str = "us-east-1"
    storage_bucket_prefix: str = "dev"

    # Observability
    log_level: str = "INFO"
    log_format: str = "console"
    log_file_path: str | None = None
    log_drain_url: str | None = None
    otel_service_name: str = "app-backend"
    otel_service_version: str = "0.1.0"
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_exporter_otlp_protocol: str = "grpc"
    otel_traces_sampler: str = "parentbased_always_on"
    otel_traces_sampler_arg: float = 1.0

    # Security
    allowed_origins: list[str] = ["http://localhost:3000"]
    request_timeout: float = 30.0  # seconds; 0 disables the timeout

    @field_validator("session_secret_key")
    @classmethod
    def secret_key_min_length(cls, v: SecretStr) -> SecretStr:
        if len(v.get_secret_value()) < 32:
            raise ValueError("SESSION_SECRET_KEY must be at least 32 characters")
        return v

    @field_validator("database_url")
    @classmethod
    def database_url_must_use_asyncpg(cls, v: str) -> str:
        if not v.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use postgresql+asyncpg:// scheme")
        return v

    @field_validator("otel_traces_sampler_arg")
    @classmethod
    def sampler_arg_range(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("OTEL_TRACES_SAMPLER_ARG must be between 0.0 and 1.0")
        return v

    @model_validator(mode="after")
    def default_locale_must_be_allowed(self) -> Settings:
        if self.default_locale not in self.allowed_locales:
            raise ValueError(
                f"DEFAULT_LOCALE '{self.default_locale}' must be in "
                f"ALLOWED_LOCALES {self.allowed_locales}"
            )
        return self

    @field_validator("allowed_locales", "allowed_origins", mode="before")
    @classmethod
    def split_comma_separated(cls, v: Any) -> Any:
        if isinstance(v, str):
            return [s.strip() for s in v.split(",") if s.strip()]
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
