"""Report and template schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from app.schemas.common import ORMModel, UuidStr, UuidStrNullable


class ReportTemplateCreate(ORMModel):
    name: str = Field(..., min_length=1, max_length=255)
    report_type: str = Field(..., min_length=1, max_length=100)
    language: str = Field("en", max_length=10)
    sections: list[dict[str, Any]] = Field(..., min_length=1)
    formatting: dict[str, Any] | None = None
    is_default: bool = False
    approval_workflow: str = Field("review_required", pattern="^(automatic|review_required|approval_required)$")
    description: str | None = Field(None, max_length=2000)


class ReportTemplateResponse(ORMModel):
    id: UuidStr
    name: str
    report_type: str
    language: str
    version: int
    sections: list[dict[str, Any]]
    formatting: dict[str, Any] | None
    is_default: bool
    is_active: bool
    approval_workflow: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class ReportCreate(ORMModel):
    research_task_id: str | None = None
    template_id: str
    report_type: str = Field(..., min_length=1, max_length=100)
    title: str = Field(..., min_length=1, max_length=512)
    language: str = Field("en", max_length=10)


class ReportResponse(ORMModel):
    id: UuidStr
    research_task_id: UuidStrNullable
    template_id: UuidStr
    report_type: str
    title: str
    language: str
    status: str
    document_revision: int
    approval_status: str
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_notes: str | None
    file_path: str | None
    publication_date: datetime | None
    created_at: datetime
    updated_at: datetime


class ApprovalRequest(ORMModel):
    action: str = Field(..., pattern="^(approve|reject)$")
    reviewer: str = Field(..., min_length=1, max_length=255)
    notes: str | None = Field(None, max_length=2000)
