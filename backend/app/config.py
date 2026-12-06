"""Application configuration via environment variables."""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "CTI Platform API"
    environment: str = "development"
    log_level: str = "INFO"
    debug: bool = Field(default=False)

    # Database
    database_url: str = "postgresql+asyncpg://cti:cti@postgres:5432/cti"

    # Redis / Celery
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/1"

    # File storage
    storage_root: str = "/data/cti-platform/data/storage"

    # CORS (comma-separated origins; parsed to a list)
    cors_origins: str = "http://localhost:3000"

    # AI provider (not configured until provider is selected)
    ai_provider: str = ""
    ai_model: str = ""
    ai_api_key: str = ""
    ai_base_url: str = ""

    # Milestone 5 — AI gateway administrative protection (§3). Server-side only;
    # required for provider-profile mutations. Never exposed to the frontend,
    # never logged. Empty means provider mutation fails closed.
    admin_api_token: str = ""

    # Master encryption key for provider API keys stored in the database
    # (AI Provider Configuration). A URL-safe 32-byte key generated with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Server-side only: never exposed to the frontend, never placed in a
    # NEXT_PUBLIC_* variable, never committed. Losing this key makes encrypted
    # provider credentials unrecoverable. Empty => secret operations fail closed.
    ai_credential_encryption_key: str = ""
    # Version of the master key currently in use (for future key rotation).
    ai_credential_encryption_key_version: int = 1

    # NVD synchronization (Milestone 4). API key is optional and server-side only;
    # it is never exposed to the frontend (§15).
    nvd_api_key: str = ""
    nvd_base_url: str = "https://services.nvd.nist.gov/rest/json/cves/2.0"
    nvd_request_interval_seconds: float = 6.0
    nvd_page_size: int = 50
    nvd_max_results_per_run: int = 200
    cisa_kev_url: str = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"

    # Security
    allowed_hosts: str = "*"
    rate_limit_per_minute: int = 60

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse the comma-separated CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        """Parse the comma-separated allowed hosts into a list."""
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()
