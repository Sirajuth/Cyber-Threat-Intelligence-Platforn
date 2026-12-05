"""Collection runs API (Milestone 2 §18)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.collection_attempt import CollectionAttempt
from app.models.collection_job import CollectionJob
from app.schemas.common import MessageResponse, PaginatedResponse
from app.services.collection.runner import cancel_run

router = APIRouter(prefix="/collection-runs", tags=["collection"])


class CollectionRunResponse:
    pass


def _parse_uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid identifier") from exc


def _run_to_dict(run: CollectionJob) -> dict[str, object]:
    return {
        "id": str(run.id),
        "source_id": str(run.source_id),
        "trigger": run.trigger,
        "status": run.status,
        "scheduled_for": run.scheduled_for,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "items_discovered": run.items_discovered,
        "items_created": run.items_created,
        "items_updated": run.items_updated,
        "exact_duplicates": run.exact_duplicates,
        "items_failed": run.items_failed,
        "error_code": run.error_code,
        "error_message": run.error_message,
        "created_at": run.created_at,
        "updated_at": run.updated_at,
    }


@router.get("")
async def list_runs(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    source_id: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    trigger: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List collection runs with pagination and filtering."""
    query = select(CollectionJob)
    count_query = select(func.count()).select_from(CollectionJob)

    if source_id:
        query = query.where(CollectionJob.source_id == _parse_uuid(source_id))
        count_query = count_query.where(CollectionJob.source_id == _parse_uuid(source_id))
    if status_filter:
        query = query.where(CollectionJob.status == status_filter)
        count_query = count_query.where(CollectionJob.status == status_filter)
    if trigger:
        query = query.where(CollectionJob.trigger == trigger)
        count_query = count_query.where(CollectionJob.trigger == trigger)

    total = (await db.execute(count_query)).scalar_one()
    query = query.order_by(CollectionJob.created_at.desc()).limit(limit).offset(offset)
    runs = (await db.execute(query)).scalars().all()

    return PaginatedResponse[dict](
        items=[_run_to_dict(r) for r in runs], total=total, limit=limit, offset=offset
    )


@router.get("/{run_id}")
async def get_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    run = await db.get(CollectionJob, _parse_uuid(run_id))
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    return _run_to_dict(run)


@router.get("/{run_id}/attempts")
async def list_attempts(
    run_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List processing attempts for a collection run (§8)."""
    run_uuid = _parse_uuid(run_id)
    count_query = (
        select(func.count()).select_from(CollectionAttempt)
        .where(CollectionAttempt.collection_job_id == run_uuid)
    )
    total = (await db.execute(count_query)).scalar_one()
    query = (
        select(CollectionAttempt)
        .where(CollectionAttempt.collection_job_id == run_uuid)
        .order_by(CollectionAttempt.attempt_number)
        .limit(limit)
        .offset(offset)
    )
    attempts = (await db.execute(query)).scalars().all()
    items = [
        {
            "id": str(a.id),
            "attempt_number": a.attempt_number,
            "status": a.status,
            "requested_url": a.requested_url,
            "final_url": a.final_url,
            "http_status": a.http_status,
            "content_type": a.content_type,
            "response_size_bytes": a.response_size_bytes,
            "duration_ms": a.duration_ms,
            "redirect_count": a.redirect_count,
            "error_code": a.error_code,
            "error_message": a.error_message,
            "retryable": bool(a.retryable),
            "started_at": a.started_at,
            "completed_at": a.completed_at,
        }
        for a in attempts
    ]
    return PaginatedResponse[dict](items=items, total=total, limit=limit, offset=offset)


@router.post("/{run_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Retry a failed collection run (bounded by max attempts, §15)."""
    from app.models.enums import CollectionTrigger
    from app.services.collection.runner import create_run

    run = await db.get(CollectionJob, _parse_uuid(run_id))
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    if run.status not in ("failed", "cancelled"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=f"Run is not retryable in state {run.status}")
    source = await db.get(Source, run.source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")

    new_run, created = await create_run(
        db, source=source, trigger=CollectionTrigger.RETRY, slot=f"retry:{run.id}",
        refresh=True,
    )
    await db.commit()
    return {"run_id": str(new_run.id), "status": new_run.status, "created": created}


@router.post("/{run_id}/cancel", status_code=status.HTTP_200_OK)
async def cancel(run_id: str, db: AsyncSession = Depends(get_db)) -> MessageResponse:
    """Cancel a pending/running collection run."""
    run = await db.get(CollectionJob, _parse_uuid(run_id))
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    cancelled = await cancel_run(db, run=run)
    await db.commit()
    if not cancelled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=f"Run cannot be cancelled in state {run.status}")
    return MessageResponse(message="Run cancelled")


# Imported late to avoid circular import at module load.
from app.models.source import Source  # noqa: E402
