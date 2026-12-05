"""Source management API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.enums import CollectionTrigger, SourceStatus
from app.models.source import Source
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.source import SourceCreate, SourceResponse, SourceUpdate
from app.services.collection.runner import create_run
from app.security.url_validator import URLValidationError

router = APIRouter(prefix="/sources", tags=["sources"])


def _parse_uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid identifier") from exc


@router.get("", response_model=PaginatedResponse[SourceResponse])
async def list_sources(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    enabled: bool | None = None,
    source_type: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[SourceResponse]:
    """List configured sources with pagination and filtering."""
    query = select(Source)
    count_query = select(func.count()).select_from(Source)

    if enabled is not None:
        query = query.where(Source.enabled == enabled)
        count_query = count_query.where(Source.enabled == enabled)
    if source_type:
        query = query.where(Source.source_type == source_type)
        count_query = count_query.where(Source.source_type == source_type)

    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    query = query.order_by(Source.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    sources = result.scalars().all()

    return PaginatedResponse[SourceResponse](
        items=[SourceResponse.model_validate(s) for s in sources],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def create_source(
    data: SourceCreate,
    db: AsyncSession = Depends(get_db),
) -> SourceResponse:
    """Create a new intelligence collection source."""
    source = Source(**data.model_dump())
    db.add(source)
    await db.flush()
    await db.refresh(source)
    return SourceResponse.model_validate(source)


@router.get("/{source_id}", response_model=SourceResponse)
async def get_source(
    source_id: str,
    db: AsyncSession = Depends(get_db),
) -> SourceResponse:
    """Retrieve a single source by ID."""
    result = await db.execute(select(Source).where(Source.id == _parse_uuid(source_id)))
    source = result.scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return SourceResponse.model_validate(source)


@router.patch("/{source_id}", response_model=SourceResponse)
async def update_source(
    source_id: str,
    data: SourceUpdate,
    db: AsyncSession = Depends(get_db),
) -> SourceResponse:
    """Update an existing source."""
    result = await db.execute(select(Source).where(Source.id == _parse_uuid(source_id)))
    source = result.scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")

    updates = data.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(source, field, value)

    await db.flush()
    await db.refresh(source)
    return SourceResponse.model_validate(source)


@router.delete("/{source_id}", response_model=MessageResponse)
async def delete_source(
    source_id: str,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Delete a source."""
    result = await db.execute(select(Source).where(Source.id == _parse_uuid(source_id)))
    source = result.scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    await db.delete(source)
    return MessageResponse(message="Source deleted")


@router.post("/{source_id}/enable", response_model=SourceResponse)
async def enable_source(source_id: str, db: AsyncSession = Depends(get_db)) -> SourceResponse:
    """Enable a source and set its status to ACTIVE."""
    source = await _get_source_or_404(db, source_id)
    source.enabled = True
    source.status = SourceStatus.ACTIVE
    await db.flush()
    await db.refresh(source)
    return SourceResponse.model_validate(source)


@router.post("/{source_id}/pause", response_model=SourceResponse)
async def pause_source(source_id: str, db: AsyncSession = Depends(get_db)) -> SourceResponse:
    """Pause a source (stops scheduled collection; manual triggers still allowed)."""
    source = await _get_source_or_404(db, source_id)
    source.status = SourceStatus.PAUSED
    await db.flush()
    await db.refresh(source)
    return SourceResponse.model_validate(source)


@router.post("/{source_id}/collect", status_code=status.HTTP_202_ACCEPTED)
async def collect_source(
    source_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Trigger an immediate manual collection run for a source (async, §18).

    Enqueues collection via the transactional outbox and returns without waiting.
    """
    source = await _get_source_or_404(db, source_id)
    run, created = await create_run(db, source=source, trigger=CollectionTrigger.MANUAL)
    await db.commit()
    return {"run_id": str(run.id), "status": run.status, "created": created}


@router.post("/discover-feed", status_code=status.HTTP_200_OK)
async def discover_feed(url: str, db: AsyncSession = Depends(get_db)) -> dict[str, object]:
    """Discover RSS/Atom feeds from a submitted page URL (bounded, §18).

    Inspects ONLY the submitted page and a small bounded number of safe
    candidates; never crawls the whole domain.
    """
    from app.services.feed_discovery import discover_feeds

    try:
        candidates = await discover_feeds(url)
    except URLValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY,
                            detail="Feed discovery failed") from exc
    return {"url": url, "candidates": candidates}


async def _get_source_or_404(db: AsyncSession, source_id: str) -> Source:
    result = await db.execute(select(Source).where(Source.id == _parse_uuid(source_id)))
    source = result.scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return source
