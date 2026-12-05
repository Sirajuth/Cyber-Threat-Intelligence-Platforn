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
    # Milestone 6 lifecycle status (§11): draft / active / retired / invalid.
    template_state: str = "active"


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
    # Milestone 6 fields.
    template_version: int = 1
    template_version_id: UuidStrNullable = None
    generation_identity: str | None = None
    human_document_id: str | None = None
    classification_marking: str | None = None
    handling_instructions: str | None = None
    publication_state: str = "unpublished"
    file_size: int | None = None
    file_hash: str | None = None


class ApprovalRequest(ORMModel):
    action: str = Field(..., pattern="^(approve|reject)$")
    reviewer: str = Field(..., min_length=1, max_length=255)
    notes: str | None = Field(None, max_length=2000)


# ---------------------------------------------------------------------------
# Milestone 6 — report templates and DOCX generation
# ---------------------------------------------------------------------------


class ReportGenerateRequest(ReportCreate):
    """Request to generate a DOCX report from an eligible research revision (§10)."""

    refresh: bool = False
    classification_marking: str | None = Field(None, max_length=100)
    handling_instructions: str | None = Field(None, max_length=2000)
    reporting_period_start: datetime | None = None
    reporting_period_end: datetime | None = None


class ReportTemplateVersionResponse(ORMModel):
    id: UuidStr
    template_id: UuidStr
    version: int
    name: str
    sections: list[dict[str, Any]]
    formatting: dict[str, Any] | None
    approval_workflow: str
    description: str | None
    change_summary: str | None
    template_state: str
    created_at: datetime


class ReportDocumentRevisionResponse(ORMModel):
    id: UuidStr
    report_id: UuidStr
    revision: int
    generation_identity: str
    research_revision_id: UuidStrNullable
    template_version: int
    renderer_version: str
    document_revision: int
    input_snapshot_fingerprint: str
    output_checksum: str | None
    file_name: str | None
    mime_type: str | None
    file_size: int | None
    page_count_estimate: int | None
    status: str
    validation: str
    validation_detail: dict[str, Any] | None
    provider_metadata: dict[str, Any] | None
    generated_at: datetime | None
    created_at: datetime


class ReportPreviewResponse(ORMModel):
    """Report preview metadata (no file bytes) (§4)."""

    id: UuidStr
    human_document_id: str | None
    title: str
    report_type: str
    language: str
    status: str
    approval_status: str
    publication_state: str
    document_revision: int
    classification_marking: str | None
    file_name: str | None
    file_size: int | None
    page_count_estimate: int | None
    output_checksum: str | None
    renderer_version: str | None
    created_at: datetime


class TemplateCreateVersionRequest(ORMModel):
    """Create a new immutable template version (§11)."""

    name: str = Field(..., min_length=1, max_length=255)
    sections: list[dict[str, Any]] = Field(..., min_length=1)
    formatting: dict[str, Any] | None = None
    description: str | None = Field(None, max_length=2000)
    approval_workflow: str | None = Field(
        None, pattern="^(automatic|review_required|approval_required)$"
    )
    change_summary: str | None = Field(None, max_length=2000)
