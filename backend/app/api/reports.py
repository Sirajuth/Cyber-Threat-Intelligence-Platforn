"""Report and template management API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.enums import ApprovalStatus
from app.models.report import Report
from app.models.report_document_revision import ReportDocumentRevision
from app.models.report_template import ReportTemplate
from app.models.report_template_version import ReportTemplateVersion
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.report import (
    ApprovalRequest,
    TemplateCreateVersionRequest,
    ReportCreate,
    ReportDocumentRevisionResponse,
    ReportGenerateRequest,
    ReportPreviewResponse,
    ReportResponse,
    ReportTemplateCreate,
    ReportTemplateVersionResponse,
    ReportTemplateResponse,
)

templates_router = APIRouter(prefix="/report-templates", tags=["report-templates"])
reports_router = APIRouter(prefix="/reports", tags=["reports"])


def _parse_uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid identifier") from exc


@templates_router.get("", response_model=PaginatedResponse[ReportTemplateResponse])
async def list_templates(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    report_type: str | None = None,
    language: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ReportTemplateResponse]:
    """List report templates."""
    query = select(ReportTemplate)
    count_query = select(func.count()).select_from(ReportTemplate)

    if report_type:
        query = query.where(ReportTemplate.report_type == report_type)
        count_query = count_query.where(ReportTemplate.report_type == report_type)
    if language:
        query = query.where(ReportTemplate.language == language)
        count_query = count_query.where(ReportTemplate.language == language)

    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    query = query.order_by(ReportTemplate.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    templates = result.scalars().all()

    return PaginatedResponse[ReportTemplateResponse](
        items=[ReportTemplateResponse.model_validate(t) for t in templates],
        total=total,
        limit=limit,
        offset=offset,
    )


@templates_router.post("", response_model=ReportTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_template(
    data: ReportTemplateCreate,
    db: AsyncSession = Depends(get_db),
) -> ReportTemplateResponse:
    """Create a report template. Setting is_default clears other defaults for type+language."""
    template = ReportTemplate(**data.model_dump())

    if data.is_default:
        existing_defaults = await db.execute(
            select(ReportTemplate).where(
                ReportTemplate.report_type == data.report_type,
                ReportTemplate.language == data.language,
                ReportTemplate.is_default == True,  # noqa: E712
            )
        )
        for existing in existing_defaults.scalars():
            existing.is_default = False

    db.add(template)
    await db.flush()
    await db.refresh(template)
    return ReportTemplateResponse.model_validate(template)


@templates_router.get("/{template_id}", response_model=ReportTemplateResponse)
async def get_template(
    template_id: str,
    db: AsyncSession = Depends(get_db),
) -> ReportTemplateResponse:
    """Retrieve a template by ID."""
    result = await db.execute(select(ReportTemplate).where(ReportTemplate.id == _parse_uuid(template_id)))
    template = result.scalar_one_or_none()
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    return ReportTemplateResponse.model_validate(template)


@reports_router.get("", response_model=PaginatedResponse[ReportResponse])
async def list_reports(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: str | None = Query(None, alias="status"),
    approval_filter: str | None = Query(None, alias="approval_status"),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ReportResponse]:
    """List reports."""
    query = select(Report)
    count_query = select(func.count()).select_from(Report)

    if status_filter:
        query = query.where(Report.status == status_filter)
        count_query = count_query.where(Report.status == status_filter)
    if approval_filter:
        query = query.where(Report.approval_status == approval_filter)
        count_query = count_query.where(Report.approval_status == approval_filter)

    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    query = query.order_by(Report.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    reports = result.scalars().all()

    return PaginatedResponse[ReportResponse](
        items=[ReportResponse.model_validate(r) for r in reports],
        total=total,
        limit=limit,
        offset=offset,
    )


@reports_router.post("", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
async def create_report(
    data: ReportCreate,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Create a report generation request (document generation is a deferred milestone).

    Approval workflow is determined by the template's configuration.
    """
    template_result = await db.execute(
        select(ReportTemplate).where(ReportTemplate.id == _parse_uuid(data.template_id))
    )
    template = template_result.scalar_one_or_none()
    if template is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Template not found")

    approval_map = {
        "automatic": ApprovalStatus.NOT_REQUIRED,
        "review_required": ApprovalStatus.PENDING_REVIEW,
        "approval_required": ApprovalStatus.PENDING_REVIEW,
    }

    from app.services.fingerprint import report_generation_fingerprint

    fingerprint = report_generation_fingerprint(
        research_task_id=data.research_task_id,
        research_revision=1,
        report_type=data.report_type,
        language=data.language,
        template_id=data.template_id,
        template_version=template.version,
        document_revision=1,
    )

    report = Report(
        research_task_id=_parse_uuid(data.research_task_id) if data.research_task_id else None,
        template_id=template.id,
        report_type=data.report_type,
        title=data.title,
        language=data.language,
        approval_status=approval_map.get(template.approval_workflow, ApprovalStatus.PENDING_REVIEW),
        generation_fingerprint=fingerprint,
    )
    db.add(report)
    await db.flush()
    await db.refresh(report)
    return ReportResponse.model_validate(report)


@reports_router.get("/{report_id}", response_model=ReportResponse)
async def get_report(
    report_id: str,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Retrieve a report by ID."""
    result = await db.execute(select(Report).where(Report.id == _parse_uuid(report_id)))
    report = result.scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return ReportResponse.model_validate(report)


@reports_router.post("/{report_id}/approval", response_model=ReportResponse)
async def review_report(
    report_id: str,
    data: ApprovalRequest,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Approve or reject a report awaiting review."""
    result = await db.execute(select(Report).where(Report.id == _parse_uuid(report_id)))
    report = result.scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    if report.approval_status != ApprovalStatus.PENDING_REVIEW:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Report is not awaiting review (current: {report.approval_status})",
        )

    from datetime import datetime, timezone

    if data.action == "approve":
        report.approval_status = ApprovalStatus.APPROVED
    else:
        report.approval_status = ApprovalStatus.REJECTED

    report.reviewed_by = data.reviewer
    report.reviewed_at = datetime.now(timezone.utc)
    report.review_notes = data.notes

    await db.flush()
    await db.refresh(report)
    return ReportResponse.model_validate(report)


# ---------------------------------------------------------------------------
# Milestone 6 — report templates and DOCX generation
# ---------------------------------------------------------------------------

def _preview_from_report(report: Report) -> ReportPreviewResponse:
    """Build preview metadata for a report (no file bytes) (§4)."""
    return ReportPreviewResponse(
        id=str(report.id),
        human_document_id=report.human_document_id,
        title=report.title,
        report_type=report.report_type,
        language=report.language,
        status=report.status,
        approval_status=report.approval_status,
        publication_state=report.publication_state,
        document_revision=report.document_revision,
        classification_marking=report.classification_marking,
        file_name=(report.file_path.rsplit("/", 1)[-1] if report.file_path else None),
        file_size=report.file_size,
        page_count_estimate=None,
        output_checksum=report.file_hash,
        renderer_version=None,
        created_at=report.created_at,
    )


@reports_router.post("/generate", response_model=ReportResponse,
                     status_code=status.HTTP_202_ACCEPTED)
async def generate_report(
    data: ReportGenerateRequest,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Create/reuse a report generation request and enqueue DOCX rendering (§10).

    Returns 202. The report row and its transactional outbox event are persisted
    atomically; the outbox dispatcher enqueues the Celery rendering task. The
    request never calls apply_async directly.
    """
    from app.services.reports.generator import GenerationRequest, request_report_generation

    if data.refresh and not data.research_task_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="refresh requires research_task_id",
        )

    request = GenerationRequest(
        research_task_id=data.research_task_id,
        template_id=data.template_id,
        report_type=data.report_type,
        title=data.title,
        language=data.language,
        refresh=data.refresh,
        classification_marking=data.classification_marking,
        handling_instructions=data.handling_instructions,
        reporting_period_start=data.reporting_period_start,
        reporting_period_end=data.reporting_period_end,
    )
    try:
        result = await request_report_generation(db, request)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    report = await db.get(Report, UUID(result["report_id"]))
    return ReportResponse.model_validate(report)


@reports_router.post("/{report_id}/retry", response_model=ReportResponse)
async def retry_report(report_id: str, db: AsyncSession = Depends(get_db)) -> ReportResponse:
    """Retry a failed report generation (§10 failed->retryable)."""
    report = await db.get(Report, _parse_uuid(report_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if report.status != "failed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Report is not failed (current: {report.status})",
        )
    report.status = "pending"
    report.error_message = None
    from app.services.reports.generator import _emit_outbox

    await _emit_outbox(
        db, report,
        report.generation_identity or report.generation_fingerprint,
    )
    await db.commit()
    await db.refresh(report)
    return ReportResponse.model_validate(report)


@reports_router.get("/{report_id}/preview", response_model=ReportPreviewResponse)
async def get_report_preview(report_id: str, db: AsyncSession = Depends(get_db)) -> ReportPreviewResponse:
    """Return report preview metadata without the file bytes (§4)."""
    report = await db.get(Report, _parse_uuid(report_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    preview = _preview_from_report(report)
    revision = (await db.execute(
        select(ReportDocumentRevision)
        .where(ReportDocumentRevision.report_id == report.id)
        .order_by(ReportDocumentRevision.revision.desc()).limit(1)
    )).scalar_one_or_none()
    if revision is not None:
        preview.page_count_estimate = revision.page_count_estimate
        preview.renderer_version = revision.renderer_version
    return preview


@reports_router.get("/{report_id}/revisions",
                    response_model=PaginatedResponse[ReportDocumentRevisionResponse])
async def list_report_revisions(
    report_id: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ReportDocumentRevisionResponse]:
    """List immutable document revisions for a report (§9)."""
    report = await db.get(Report, _parse_uuid(report_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    total = (await db.execute(
        select(func.count()).select_from(ReportDocumentRevision)
        .where(ReportDocumentRevision.report_id == report.id)
    )).scalar_one()
    rows = (await db.execute(
        select(ReportDocumentRevision)
        .where(ReportDocumentRevision.report_id == report.id)
        .order_by(ReportDocumentRevision.revision.desc())
        .limit(limit).offset(offset)
    )).scalars().all()
    return PaginatedResponse[ReportDocumentRevisionResponse](
        items=[ReportDocumentRevisionResponse.model_validate(r) for r in rows],
        total=total, limit=limit, offset=offset,
    )


@reports_router.get("/{report_id}/download")
async def download_report(report_id: str, db: AsyncSession = Depends(get_db)):
    """Stream a completed report DOCX (§4 safe downloads).

    Only completed, validated documents are downloadable. The stored relative
    path is resolved through the path-traversal-safe FileStorage.
    """
    from fastapi.responses import Response

    report = await db.get(Report, _parse_uuid(report_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if report.status != "completed" or not report.file_path:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Report document is not available for download",
        )
    from app.services.file_storage import FileStorage, StorageError

    storage = FileStorage()
    try:
        data = storage.read_bytes(report.file_path)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    file_name = report.file_path.rsplit("/", 1)[-1]
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@templates_router.get("/{template_id}/versions",
                      response_model=PaginatedResponse[ReportTemplateVersionResponse])
async def list_template_versions(
    template_id: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ReportTemplateVersionResponse]:
    """List immutable versions of a report template (§9)."""
    template = await db.get(ReportTemplate, _parse_uuid(template_id))
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    total = (await db.execute(
        select(func.count()).select_from(ReportTemplateVersion)
        .where(ReportTemplateVersion.template_id == template.id)
    )).scalar_one()
    rows = (await db.execute(
        select(ReportTemplateVersion)
        .where(ReportTemplateVersion.template_id == template.id)
        .order_by(ReportTemplateVersion.version.desc())
        .limit(limit).offset(offset)
    )).scalars().all()
    return PaginatedResponse[ReportTemplateVersionResponse](
        items=[ReportTemplateVersionResponse.model_validate(v) for v in rows],
        total=total, limit=limit, offset=offset,
    )

# ---------------------------------------------------------------------------
# Milestone 6 — template lifecycle (§11, §12, §37)
# ---------------------------------------------------------------------------

def _snapshot_version(db: AsyncSession, template: ReportTemplate, change_summary: str | None) -> ReportTemplateVersion:
    """Create a new immutable version snapshot for a template (§11)."""
    return ReportTemplateVersion(
        template_id=template.id,
        version=template.version,
        name=template.name,
        sections=template.sections,
        formatting=template.formatting,
        approval_workflow=template.approval_workflow,
        description=template.description,
        template_state=template.template_state,
        change_summary=change_summary,
    )


@templates_router.post("/{template_id}/validate")
async def validate_template(template_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Validate a template configuration against the safe declarative schema (§12)."""
    template = await db.get(ReportTemplate, _parse_uuid(template_id))
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    from app.services.reports.template_schema import validate_template_config

    errors = validate_template_config(template.sections, template.formatting)
    return {"valid": not errors, "errors": errors}


@templates_router.post("/{template_id}/create-version", response_model=ReportTemplateResponse)
async def create_template_version(
    template_id: str,
    data: TemplateCreateVersionRequest,
    db: AsyncSession = Depends(get_db),
) -> ReportTemplateResponse:
    """Create a new immutable version of a template (§11).

    Editing an active template creates a new version; the prior version snapshot
    is preserved. Validated against the safe schema before the new version is
    accepted (§12). Rejects unsafe configuration with 422.
    """
    from app.services.reports.template_schema import validate_template_config

    template = await db.get(ReportTemplate, _parse_uuid(template_id))
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")

    errors = validate_template_config(data.sections, data.formatting)
    if errors:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Invalid template configuration: " + "; ".join(errors[:5]))

    # Preserve the outgoing state as an immutable snapshot before mutating.
    db.add(_snapshot_version(db, template, "Superseded by a newer version."))

    template.name = data.name
    template.sections = data.sections
    template.formatting = data.formatting
    if data.description is not None:
        template.description = data.description
    if data.approval_workflow is not None:
        template.approval_workflow = data.approval_workflow
    template.version = template.version + 1
    template.template_state = "draft"

    db.add(_snapshot_version(db, template, data.change_summary or "New version created."))
    await db.flush()
    await db.refresh(template)
    return ReportTemplateResponse.model_validate(template)


@templates_router.post("/{template_id}/activate", response_model=ReportTemplateResponse)
async def activate_template(template_id: str, db: AsyncSession = Depends(get_db)) -> ReportTemplateResponse:
    """Activate a template after validating its configuration (§11, §12)."""
    from app.services.reports.template_schema import validate_template_config

    template = await db.get(ReportTemplate, _parse_uuid(template_id))
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    errors = validate_template_config(template.sections, template.formatting)
    if errors:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Cannot activate invalid template: " + "; ".join(errors[:5]))
    template.template_state = "active"
    template.is_active = True
    await db.flush()
    await db.refresh(template)
    return ReportTemplateResponse.model_validate(template)


@templates_router.post("/{template_id}/retire", response_model=ReportTemplateResponse)
async def retire_template(template_id: str, db: AsyncSession = Depends(get_db)) -> ReportTemplateResponse:
    """Retire a template (§11). Retired templates are not offered for new reports."""
    template = await db.get(ReportTemplate, _parse_uuid(template_id))
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    template.template_state = "retired"
    template.is_active = False
    if template.is_default:
        template.is_default = False
    await db.flush()
    await db.refresh(template)
    return ReportTemplateResponse.model_validate(template)


@templates_router.post("/{template_id}/set-default", response_model=ReportTemplateResponse)
async def set_default_template(template_id: str, db: AsyncSession = Depends(get_db)) -> ReportTemplateResponse:
    """Set a template as the default for its (report_type, language) (§11).

    Enforces the database uniqueness constraint transactionally: clears any
    existing default for the same type+language first, then sets this one.
    """
    template = await db.get(ReportTemplate, _parse_uuid(template_id))
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")

    existing = (await db.execute(
        select(ReportTemplate).where(
            ReportTemplate.report_type == template.report_type,
            ReportTemplate.language == template.language,
            ReportTemplate.is_default == True,  # noqa: E712
        )
    )).scalars().all()
    for row in existing:
        row.is_default = False

    template.is_default = True
    template.is_active = True
    if template.template_state == "draft":
        template.template_state = "active"
    await db.flush()
    await db.refresh(template)
    return ReportTemplateResponse.model_validate(template)


@templates_router.get("/{template_id}/export")
async def export_template(template_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Export a template configuration as versioned JSON (§34).

    Exports declarative configuration only — no secrets, no file paths, no
    executable expressions.
    """
    template = await db.get(ReportTemplate, _parse_uuid(template_id))
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    return {
        "schema_version": "report-template/1",
        "name": template.name,
        "report_type": template.report_type,
        "language": template.language,
        "version": template.version,
        "sections": template.sections,
        "formatting": template.formatting,
        "approval_workflow": template.approval_workflow,
        "description": template.description,
        "template_state": template.template_state,
    }
