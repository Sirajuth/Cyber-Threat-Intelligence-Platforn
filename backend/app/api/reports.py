"""Report and template management API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.enums import ApprovalStatus
from app.models.report import Report
from app.models.report_template import ReportTemplate
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.report import (
    ApprovalRequest,
    ReportCreate,
    ReportResponse,
    ReportTemplateCreate,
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
