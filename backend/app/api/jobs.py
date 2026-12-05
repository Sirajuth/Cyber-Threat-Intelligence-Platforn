"""Generation jobs and activity API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from datetime import datetime
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.collection_job import CollectionJob
from app.models.generation_attempt import GenerationAttempt
from app.schemas.common import ORMModel, PaginatedResponse, UuidStr, UuidStrNullable

router = APIRouter(prefix="/jobs", tags=["jobs"])


class CollectionJobResponse(ORMModel):
    id: UuidStr
    source_id: UuidStr
    status: str
    trigger: str
    started_at: datetime | None
    completed_at: datetime | None
    items_discovered: int
    items_new: int
    items_duplicate: int
    items_failed: int
    created_at: datetime


class GenerationAttemptResponse(ORMModel):
    id: UuidStr
    report_id: UuidStrNullable
    research_task_id: UuidStrNullable
    celery_task_id: str | None
    attempt_number: int
    status: str
    started_at: datetime
    completed_at: datetime | None


class AuditLogResponse(ORMModel):
    id: UuidStr
    actor: UuidStrNullable
    action: str
    resource_type: str
    resource_id: UuidStrNullable
    outcome: str | None
    created_at: datetime


@router.get("/collection", response_model=PaginatedResponse[CollectionJobResponse])
async def list_collection_jobs(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[CollectionJobResponse]:
    """List collection job history."""
    total_result = await db.execute(select(func.count()).select_from(CollectionJob))
    total = total_result.scalar_one()
    result = await db.execute(
        select(CollectionJob).order_by(CollectionJob.created_at.desc()).limit(limit).offset(offset)
    )
    jobs = result.scalars().all()
    return PaginatedResponse[CollectionJobResponse](
        items=[CollectionJobResponse.model_validate(j) for j in jobs],
        total=total, limit=limit, offset=offset,
    )


@router.get("/generation", response_model=PaginatedResponse[GenerationAttemptResponse])
async def list_generation_attempts(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[GenerationAttemptResponse]:
    """List generation processing attempts."""
    total_result = await db.execute(select(func.count()).select_from(GenerationAttempt))
    total = total_result.scalar_one()
    result = await db.execute(
        select(GenerationAttempt).order_by(GenerationAttempt.started_at.desc())
        .limit(limit).offset(offset)
    )
    attempts = result.scalars().all()
    return PaginatedResponse[GenerationAttemptResponse](
        items=[GenerationAttemptResponse.model_validate(a) for a in attempts],
        total=total, limit=limit, offset=offset,
    )


@router.get("/activity", response_model=PaginatedResponse[AuditLogResponse])
async def list_activity(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AuditLogResponse]:
    """List recent audit activity."""
    total_result = await db.execute(select(func.count()).select_from(AuditLog))
    total = total_result.scalar_one()
    result = await db.execute(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
    )
    logs = result.scalars().all()
    return PaginatedResponse[AuditLogResponse](
        items=[AuditLogResponse.model_validate(log) for log in logs],
        total=total, limit=limit, offset=offset,
    )
