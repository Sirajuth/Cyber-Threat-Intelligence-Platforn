"""Research task schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field, field_validator

from app.schemas.common import ORMModel, UuidStr


class ResearchTaskCreate(ORMModel):
    research_type: str = Field(
        ...,
        pattern="^(topic|threat|incident|malware|apt|campaign|vulnerability|advisory|actor)$",
    )
    topic: str = Field(..., min_length=1, max_length=1000)
    category: str | None = Field(None, max_length=50)
    geographic_scope: str | None = Field(None, max_length=100)
    date_range_start: datetime | None = None
    date_range_end: datetime | None = None
    language: str = Field("en", max_length=10)
    research_depth: str = Field("standard", pattern="^(quick|standard|deep)$")
    source_scope: list[str] | None = None
    refresh: bool = False

    @field_validator("date_range_end")
    @classmethod
    def validate_date_range(cls, v: datetime | None, info) -> datetime | None:
        start = info.data.get("date_range_start")
        if v and start and v < start:
            raise ValueError("date_range_end must be after date_range_start")
        return v


class ResearchTaskResponse(ORMModel):
    id: UuidStr
    research_type: str
    topic: str
    category: str | None
    geographic_scope: str | None
    language: str
    research_depth: str
    status: str
    revision: int
    result: dict[str, Any] | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
