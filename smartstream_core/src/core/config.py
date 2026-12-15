"""Centralized settings, loaded from the environment (or a local .env file)."""

import secrets
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Secure-by-default: production mode, admin disabled until a strong password is set."""

    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "postgresql+asyncpg://smartstream:smartstream@localhost:5435/smartstream"

    api_title: str = "SmartStream API Core"
    api_version: str = "8.0.0"
    environment: Literal["production", "development", "test"] = "production"
    sentry_dsn: str | None = None
    cors_origins: list[str] = ["http://localhost:3000"]

    # A per-process random default keeps sessions safe when unset (they simply reset on restart).
    session_secret: SecretStr = Field(default_factory=lambda: SecretStr(secrets.token_urlsafe(32)))
    admin_password: SecretStr | None = None

    free_quota_hours: float = 5.0
    analyze_rate_limit: str = "30/minute"
    register_rate_limit: str = "3/hour"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("admin_password")
    @classmethod
    def _admin_password_is_strong(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not value.get_secret_value():
            return None  # ADMIN_PASSWORD= (empty) means off, as when unset
        # Length is the only property that defeats online brute force on a single shared secret.
        if value is not None and len(value.get_secret_value()) < 16:
            raise ValueError("ADMIN_PASSWORD must be at least 16 characters")
        return value


settings = Settings()
