"""Source schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field, model_validator
from pydantic import field_validator

from app.schemas.common import ORMModel, UuidStr


_SOURCE_TYPE_PATTERN = "^(rss|atom|website|api|manual)$"


def _validate_external(value: str | None) -> str | None:
    if value is None:
        return None
    from app.security.url_validator import URLValidationError, validate_external_url

    try:
        return validate_external_url(value)
    except URLValidationError as exc:
        raise ValueError(str(exc)) from exc


class SourceCreate(ORMModel):
    name: str = Field(..., min_length=1, max_length=255)
    source_type: str = Field(..., pattern=_SOURCE_TYPE_PATTERN)
    base_url: str | None = Field(None, max_length=2048)
    feed_url: str | None = Field(None, max_length=2048)
    # Backward-compatible alias accepted by the API; mapped to base_url/feed_url.
    url: str | None = Field(None, max_length=2048, exclude=True)
    status: str = Field("active", pattern="^(active|paused|degraded|disabled)$")
    reliability_tier: str = Field(
        "unknown", pattern="^(authoritative|established|secondary|unknown)$"
    )
    default_language: str = Field("en", max_length=10)
    robots_policy: str = Field("respect", pattern="^(respect|ignore)$")
    request_timeout_seconds: int = Field(30, ge=1, le=300)
    max_response_size_bytes: int = Field(5 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    description: str | None = Field(None, max_length=2000)
    reliability_score: int = Field(50, ge=0, le=100)
    collection_interval_minutes: int = Field(60, ge=1, le=10080)
    enabled: bool = True
    config: dict[str, Any] | None = None

    @field_validator("base_url", "feed_url", "url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        return _validate_external(v)

    @model_validator(mode="after")
    def _map_url_alias(self) -> "SourceCreate":
        """Map legacy `url` to base_url/feed_url based on source type."""
        if self.url:
            if self.source_type in ("rss", "atom"):
                if not self.feed_url:
                    self.feed_url = self.url
            else:
                if not self.base_url:
                    self.base_url = self.url
        return self


class SourceUpdate(ORMModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    base_url: str | None = Field(None, max_length=2048)
    feed_url: str | None = Field(None, max_length=2048)
    url: str | None = Field(None, max_length=2048, exclude=True)
    status: str | None = Field(None, pattern="^(active|paused|degraded|disabled)$")
    reliability_tier: str | None = Field(
        None, pattern="^(authoritative|established|secondary|unknown)$"
    )
    default_language: str | None = Field(None, max_length=10)
    robots_policy: str | None = Field(None, pattern="^(respect|ignore)$")
    request_timeout_seconds: int | None = Field(None, ge=1, le=300)
    max_response_size_bytes: int | None = Field(None, ge=1024, le=50 * 1024 * 1024)
    description: str | None = Field(None, max_length=2000)
    reliability_score: int | None = Field(None, ge=0, le=100)
    collection_interval_minutes: int | None = Field(None, ge=1, le=10080)
    enabled: bool | None = None
    config: dict[str, Any] | None = None

    @field_validator("base_url", "feed_url", "url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        return _validate_external(v)

    @model_validator(mode="after")
    def _map_url_alias(self) -> "SourceUpdate":
        if self.url:
            if not self.base_url and not self.feed_url:
                self.base_url = self.url
        return self


class SourceResponse(ORMModel):
    id: UuidStr
    name: str
    source_type: str
    base_url: str | None
    feed_url: str | None
    status: str
    reliability_tier: str
    default_language: str
    request_timeout_seconds: int
    max_response_size_bytes: int
    description: str | None
    reliability_score: int
    collection_interval_minutes: int
    enabled: bool
    last_collected_at: datetime | None
    next_collection_time: datetime | None
    consecutive_failures: int
    last_error_code: str | None
    last_error_time: datetime | None
    created_at: datetime
    updated_at: datetime
