"""Centralized Settings Management using Pydantic Settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or defaults."""

    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5435/smartstream"

    api_title: str = "SmartStream API Core"
    api_version: str = "7.0.0"
    api_contract_version: str = "2026-08"
    environment: str = "development"
    sentry_dsn: str | None = None
    admin_secret_key: str = "super_secret_admin_key_for_demo_only"




    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
