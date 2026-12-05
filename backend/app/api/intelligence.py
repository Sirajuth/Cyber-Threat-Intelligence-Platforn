"""Intelligence intake API: URL submission + manual entry (Milestone 2 §18)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.enums import CollectionTrigger, SourceType
from app.models.source import Source
from app.schemas.common import MessageResponse
from app.security.url_validator import URLValidationError, validate_external_url
from app.services.collection.ingest import IncomingItem, ingest_item
from app.services.collection.runner import create_run

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


class SubmitURLRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)
    source_id: str | None = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        try:
            return validate_external_url(v)
        except URLValidationError as exc:
            raise ValueError(str(exc)) from exc


class ManualEntryRequest(BaseModel):
    url: str | None = Field(None, max_length=2048)
    title: str = Field(..., min_length=1, max_length=512)
    author: str | None = Field(None, max_length=512)
    publisher: str | None = Field(None, max_length=255)
    language: str = Field("en", max_length=10)
    published_at: datetime | None = None
    summary: str | None = None
    text: str | None = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        try:
            return validate_external_url(v)
        except URLValidationError as exc:
            raise ValueError(str(exc)) from exc


def _parse_uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid identifier") from exc


async def _get_manual_source(db: AsyncSession, source_id: str | None) -> Source:
    """Resolve or create the implicit MANUAL source used for intake."""
    if source_id:
        source = await db.get(Source, _parse_uuid(source_id))
        if source is not None:
            return source
    result = await db.execute(
        Source.__table__.select().where(Source.source_type == SourceType.MANUAL).limit(1)
    )
    row = result.first()
    if row is not None:
        source = await db.get(Source, row.id)
        if source is not None:
            return source
    source = Source(name="Manual Intake", source_type=SourceType.MANUAL, status="active")
    db.add(source)
    await db.flush()
    return source


@router.post("/submit-url", status_code=status.HTTP_202_ACCEPTED)
async def submit_url(
    data: SubmitURLRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Submit a URL for asynchronous collection (returns without waiting, §18)."""
    # Create/reuse a WEBSITE source whose base_url is the submitted URL, so the
    # collection executor fetches exactly that page (no whole-domain crawl).
    if data.source_id:
        source = await db.get(Source, _parse_uuid(data.source_id))
        if source is None:
            raise HTTPException(status_code=404, detail="Source not found")
    else:
        source = await _get_or_create_url_source(db, data.url)
    run, created = await create_run(
        db, source=source, trigger=CollectionTrigger.URL_SUBMISSION,
        slot=f"url-submission:{data.url}",
        refresh=True,
    )
    await db.commit()
    return {"run_id": str(run.id), "status": "accepted", "url": data.url}


async def _get_or_create_url_source(db: AsyncSession, url: str) -> Source:
    """Return a WEBSITE source pinned to the submitted URL (bounded, single page)."""
    from sqlalchemy import select

    result = await db.execute(select(Source).where(Source.base_url == url))
    source = result.scalar_one_or_none()
    if source is not None:
        return source
    source = Source(
        name=f"URL submission: {url[:80]}",
        source_type=SourceType.WEBSITE,
        base_url=url,
        status="active",
        enabled=False,  # one-off submission; not a scheduled source
    )
    db.add(source)
    await db.flush()
    return source


@router.post("/manual-entry", status_code=status.HTTP_201_CREATED)
async def manual_entry(
    data: ManualEntryRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Create an article via manual entry (normalization+fingerprint+dedup+provenance)."""
    source = await _get_manual_source(db, None)
    run, _created = await create_run(
        db, source=source, trigger=CollectionTrigger.MANUAL_ENTRY, slot="manual-entry",
        refresh=True,
    )
    await runner_start(db, run)

    item = IncomingItem(
        url=data.url,
        title=data.title,
        author=data.author,
        publisher=data.publisher,
        language=data.language,
        published_at=data.published_at,
        summary=data.summary,
        text=data.text,
        feed_entry_id=f"manual:{data.title[:64]}",
    )
    outcome = await ingest_item(
        db, item=item, source_id=source.id, collection_job_id=run.id,
    )
    from app.services.collection.runner import complete_run

    await complete_run(db, run=run, discovered=1,
                       created=1 if outcome.action == "created" else 0,
                       updated=1 if outcome.action == "observation_updated" else 0,
                       exact_duplicates=1 if outcome.action == "exact_duplicate" else 0,
                       failed=0)
    await db.commit()
    return MessageResponse(
        message=f"Article ingested (action={outcome.action}, article={outcome.article.id})"
    )


async def runner_start(db: AsyncSession, run) -> None:
    from app.models.enums import CollectionStatus

    run.status = CollectionStatus.RUNNING
    run.started_at = datetime.now(timezone.utc)
    await db.flush()
