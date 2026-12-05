"""Scheduler pause-recovery and idempotency tests (Milestone 2 §17)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.collection_job import CollectionJob
from app.models.enums import CollectionTrigger, SourceStatus, SourceType
from app.models.source import Source
from app.services.collection.scheduler import select_due_sources_and_create_runs


def _as_utc(value: datetime | None) -> datetime:
    """Normalize a possibly-naive datetime to aware UTC for assertions.

    SQLite returns naive UTC datetimes; convert before comparing so the test
    exercises the same aware-UTC contract the app enforces.
    """
    assert value is not None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


async def _make_due_source(session: AsyncSession, **over) -> Source:
    params = {"name": "Due", "source_type": SourceType.RSS,
              "feed_url": "https://x.com/feed", "status": SourceStatus.ACTIVE,
              "enabled": True, "collection_interval_minutes": 60}
    params.update(over)
    source = Source(**params)
    session.add(source)
    await session.flush()
    return source


async def test_due_source_creates_run(db_session: AsyncSession):
    src = await _make_due_source(db_session, next_collection_time=datetime(2020, 1, 1, tzinfo=timezone.utc))
    factory = _factory(db_session)
    result = await select_due_sources_and_create_runs(factory)
    assert result["created"] == 1
    await db_session.refresh(src)
    assert _as_utc(src.next_collection_time) > datetime.now(timezone.utc)


async def test_scheduler_idempotent_per_slot(db_session: AsyncSession):
    src = await _make_due_source(db_session, next_collection_time=datetime(2020, 1, 1, tzinfo=timezone.utc))
    factory = _factory(db_session)
    await select_due_sources_and_create_runs(factory)
    # Run scheduler again within the same hour: no duplicate run for the slot.
    result = await select_due_sources_and_create_runs(factory)
    assert result["created"] == 0


async def test_paused_source_skipped(db_session: AsyncSession):
    await _make_due_source(db_session, status=SourceStatus.PAUSED,
                           next_collection_time=datetime(2020, 1, 1, tzinfo=timezone.utc))
    result = await select_due_sources_and_create_runs(_factory(db_session))
    assert result["created"] == 0
    assert result["skipped"] >= 1


async def test_manual_source_skipped(db_session: AsyncSession):
    """MANUAL sources have no target URL and must never be scheduled (§17)."""
    await _make_due_source(
        db_session,
        source_type=SourceType.MANUAL,
        feed_url=None,
        next_collection_time=datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    factory = _factory(db_session)
    result = await select_due_sources_and_create_runs(factory)
    assert result["created"] == 0
    assert result["skipped"] >= 1
    count = (await db_session.execute(
        select(func.count()).select_from(CollectionJob)
    )).scalar_one()
    assert count == 0


async def test_paused_machine_no_catchup_burst(db_session: AsyncSession):
    """After a long pause, at most ONE overdue run per source is created (§17)."""
    long_past = datetime.now(timezone.utc) - timedelta(days=30)
    src = await _make_due_source(db_session, next_collection_time=long_past,
                                 collection_interval_minutes=60)
    factory = _factory(db_session)
    result = await select_due_sources_and_create_runs(factory)
    # Only one run despite ~720 missed hourly intervals.
    assert result["created"] == 1
    count = (await db_session.execute(
        select(func.count()).select_from(CollectionJob)
        .where(CollectionJob.trigger == CollectionTrigger.SCHEDULED)
    )).scalar_one()
    assert count == 1
    # next_collection_time advanced to the future.
    await db_session.refresh(src)
    assert _as_utc(src.next_collection_time) > datetime.now(timezone.utc)


def _factory(session: AsyncSession):
    from sqlalchemy.ext.asyncio import async_sessionmaker
    return async_sessionmaker(session.bind, class_=AsyncSession, expire_on_commit=False)
