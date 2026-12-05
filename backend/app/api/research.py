"""Research tasks API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.enums import ResearchStatus
from app.models.research_task import ResearchTask
from app.schemas.common import PaginatedResponse
from app.schemas.research import ResearchTaskCreate, ResearchTaskResponse
from app.services.fingerprint import research_fingerprint

router = APIRouter(prefix="/research", tags=["research"])


def _parse_uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid identifier") from exc


def _build_fingerprint(data: ResearchTaskCreate) -> str:
    return research_fingerprint(
        research_type=data.research_type,
        topic=data.topic,
        geographic_scope=data.geographic_scope,
        date_range_start=data.date_range_start,
        date_range_end=data.date_range_end,
        language=data.language,
        source_scope=data.source_scope,
        research_depth=data.research_depth,
    )


@router.post("", response_model=ResearchTaskResponse, status_code=status.HTTP_201_CREATED)
async def create_research(
    data: ResearchTaskCreate,
    db: AsyncSession = Depends(get_db),
) -> ResearchTaskResponse:
    """Create a research task with deduplication.

    Behavior per PROMPT.md section 6.3:
    - Existing pending/processing task: return the existing task.
    - Existing completed task: return it unless explicit refresh requested.
    - Failed task: allow retry using the same logical identity.
    """
    fingerprint = _build_fingerprint(data)

    existing_result = await db.execute(
        select(ResearchTask).where(ResearchTask.research_fingerprint == fingerprint)
        .order_by(ResearchTask.created_at.desc()).limit(1)
    )
    existing = existing_result.scalar_one_or_none()

    if existing is not None:
        if existing.status in (ResearchStatus.PENDING, ResearchStatus.PROCESSING):
            return ResearchTaskResponse.model_validate(existing)

        if existing.status == ResearchStatus.COMPLETED and not data.refresh:
            return ResearchTaskResponse.model_validate(existing)

        # Failed task: retry. Completed + refresh: new revision.
        new_task = ResearchTask(
            research_type=data.research_type,
            topic=data.topic,
            category=data.category,
            geographic_scope=data.geographic_scope,
            date_range_start=data.date_range_start,
            date_range_end=data.date_range_end,
            language=data.language,
            research_depth=data.research_depth,
            source_scope=data.source_scope,
            research_fingerprint=fingerprint,
            status=ResearchStatus.PENDING,
            revision=existing.revision + 1,
            parent_task_id=existing.id,
            refresh_requested=data.refresh,
        )
        db.add(new_task)
        await db.flush()
        await db.refresh(new_task)
        return ResearchTaskResponse.model_validate(new_task)

    task = ResearchTask(
        research_type=data.research_type,
        topic=data.topic,
        category=data.category,
        geographic_scope=data.geographic_scope,
        date_range_start=data.date_range_start,
        date_range_end=data.date_range_end,
        language=data.language,
        research_depth=data.research_depth,
        source_scope=data.source_scope,
        research_fingerprint=fingerprint,
        status=ResearchStatus.PENDING,
    )
    db.add(task)
    await db.flush()
    await db.refresh(task)
    return ResearchTaskResponse.model_validate(task)


@router.get("", response_model=PaginatedResponse[ResearchTaskResponse])
async def list_research(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: str | None = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ResearchTaskResponse]:
    """List research tasks."""
    query = select(ResearchTask)
    count_query = select(func.count()).select_from(ResearchTask)

    if status_filter:
        query = query.where(ResearchTask.status == status_filter)
        count_query = count_query.where(ResearchTask.status == status_filter)

    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    query = query.order_by(ResearchTask.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    tasks = result.scalars().all()

    return PaginatedResponse[ResearchTaskResponse](
        items=[ResearchTaskResponse.model_validate(t) for t in tasks],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{task_id}", response_model=ResearchTaskResponse)
async def get_research(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> ResearchTaskResponse:
    """Retrieve a research task by ID."""
    result = await db.execute(select(ResearchTask).where(ResearchTask.id == _parse_uuid(task_id)))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found")
    return ResearchTaskResponse.model_validate(task)


# ---------------------------------------------------------------------------
# Milestone 5 — research execution, evidence, synthesis, review
# ---------------------------------------------------------------------------

@router.post("/{task_id}/execute", status_code=status.HTTP_202_ACCEPTED)
async def execute_research_endpoint(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Execute the deterministic research pipeline for a task (async, §workflow)."""
    from app.services.research.orchestrator import execute_research

    task = await db.execute(
        select(ResearchTask).where(ResearchTask.id == _parse_uuid(task_id))
    )
    if task.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found")
    result = await execute_research(db, task_id=_parse_uuid(task_id))
    return {
        "execution_id": result["execution_id"],
        "revision": result["revision"],
        "status": result["status"],
        "evidence_count": result["evidence_count"],
        "claim_count": result["claim_count"],
        "mode": result["mode"],
    }


@router.get("/{task_id}/executions")
async def list_research_executions(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List immutable research execution revisions (§revision history)."""
    from app.models.research.execution import ResearchExecution

    uid = _parse_uuid(task_id)
    total = (await db.execute(
        select(func.count()).select_from(ResearchExecution)
        .where(ResearchExecution.research_task_id == uid)
    )).scalar_one()
    rows = (await db.execute(
        select(ResearchExecution).where(ResearchExecution.research_task_id == uid)
        .order_by(ResearchExecution.revision.desc())
    )).scalars().all()
    items = [{
        "id": str(e.id), "revision": e.revision, "status": e.status,
        "execution_mode": e.execution_mode, "language": e.language,
        "provider_profile_id": (str(e.provider_profile_id) if e.provider_profile_id else None),
        "prompt_template_version": e.prompt_template_version,
        "review_state": e.review_state, "started_at": e.started_at,
        "completed_at": e.completed_at, "error_code": e.error_code,
        "usage": e.usage,
    } for e in rows]
    return PaginatedResponse[dict](items=items, total=total, limit=len(items), offset=0)


@router.get("/{task_id}/synthesis")
async def get_research_synthesis(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Retrieve the canonical ResearchSynthesis for the latest execution (§12)."""
    from app.models.research.execution import ResearchExecution, ResearchSynthesisRecord

    uid = _parse_uuid(task_id)
    execution = (await db.execute(
        select(ResearchExecution).where(ResearchExecution.research_task_id == uid)
        .order_by(ResearchExecution.revision.desc()).limit(1)
    )).scalar_one_or_none()
    if execution is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No research execution")
    record = (await db.execute(
        select(ResearchSynthesisRecord).where(
            ResearchSynthesisRecord.execution_id == execution.id)
    )).scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No synthesis available")
    return {
        "execution_id": str(execution.id),
        "revision": execution.revision,
        "source": record.source,
        "synthesis": record.synthesis,
        "validation_warnings": record.validation_warnings,
    }


@router.get("/{task_id}/evidence")
async def get_research_evidence(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """Retrieve the frozen evidence packet for the latest execution (§6)."""
    from app.models.research.evidence import EvidencePacket
    from app.models.research.execution import ResearchExecution

    uid = _parse_uuid(task_id)
    execution = (await db.execute(
        select(ResearchExecution).where(ResearchExecution.research_task_id == uid)
        .order_by(ResearchExecution.revision.desc()).limit(1)
    )).scalar_one_or_none()
    if execution is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No research execution")
    rows = (await db.execute(
        select(EvidencePacket).where(EvidencePacket.execution_id == execution.id)
        .order_by(EvidencePacket.item_index)
    )).scalars().all()
    items = [{
        "id": str(e.id), "item_index": e.item_index, "evidence_kind": e.evidence_kind,
        "publisher": e.publisher, "title": e.title, "excerpt": e.excerpt,
        "published_at": e.published_at, "citation_key": e.citation_key,
        "rank_score": e.rank_score, "source_article_id": (
            str(e.source_article_id) if e.source_article_id else None),
    } for e in rows]
    return PaginatedResponse[dict](items=items, total=len(items), limit=len(items), offset=0)


@router.post("/{task_id}/approve")
async def approve_research(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Approve the latest research execution (review workflow, §16)."""
    from app.models.research.execution import ResearchExecution

    uid = _parse_uuid(task_id)
    execution = (await db.execute(
        select(ResearchExecution).where(ResearchExecution.research_task_id == uid)
        .order_by(ResearchExecution.revision.desc()).limit(1)
    )).scalar_one_or_none()
    if execution is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No research execution")
    execution.review_state = "approved"
    execution.status = ResearchStatus.COMPLETED
    await db.commit()
    return {"execution_id": str(execution.id), "review_state": execution.review_state}


@router.post("/{task_id}/reject")
async def reject_research(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Reject the latest research execution (review workflow, §16)."""
    from app.models.research.execution import ResearchExecution

    uid = _parse_uuid(task_id)
    execution = (await db.execute(
        select(ResearchExecution).where(ResearchExecution.research_task_id == uid)
        .order_by(ResearchExecution.revision.desc()).limit(1)
    )).scalar_one_or_none()
    if execution is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No research execution")
    execution.review_state = "rejected"
    await db.commit()
    return {"execution_id": str(execution.id), "review_state": execution.review_state}
