"""Outbox event persistence and processing tests."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.enums import OutboxStatus
from app.models.outbox_event import OutboxEvent
from app.workers.tasks import _process_pending_outbox_events


async def test_outbox_event_persists(db_session: AsyncSession):
    event = OutboxEvent(
        event_type="report.generate",
        payload={"report_id": "test-123"},
        idempotency_key="report.generate:test-123",
    )
    db_session.add(event)
    await db_session.commit()
    await db_session.refresh(event)
    assert event.id is not None
    assert event.status == OutboxStatus.PENDING
    assert event.attempts == 0


async def test_outbox_idempotency_key_unique(db_session: AsyncSession):
    db_session.add(OutboxEvent(
        event_type="a", payload={}, idempotency_key="dup-key"
    ))
    await db_session.commit()

    db_session.add(OutboxEvent(
        event_type="b", payload={}, idempotency_key="dup-key"
    ))
    with pytest.raises(Exception):
        await db_session.commit()


async def test_outbox_processing_marks_complete(db_session: AsyncSession):
    """Events with no registered handler complete successfully."""
    event = OutboxEvent(event_type="unknown.event", payload={})
    db_session.add(event)
    await db_session.commit()

    factory = async_sessionmaker(
        db_session.bind, class_=AsyncSession, expire_on_commit=False
    )
    result = await _process_pending_outbox_events(factory)

    assert result["processed"] >= 1
    # Re-read the event in a fresh session to observe committed state.
    fresh = async_sessionmaker(db_session.bind, class_=AsyncSession, expire_on_commit=False)
    async with fresh() as s:
        stored = await s.get(OutboxEvent, event.id)
        assert stored.status == OutboxStatus.COMPLETED
        assert stored.processed_at is not None


async def test_outbox_dead_letter_after_max_attempts(db_session: AsyncSession):
    """Events exceeding max_attempts go to dead letter."""
    event = OutboxEvent(
        event_type="report.generate", payload={}, attempts=5, max_attempts=3
    )
    db_session.add(event)
    await db_session.commit()

    factory = async_sessionmaker(db_session.bind, class_=AsyncSession, expire_on_commit=False)
    result = await _process_pending_outbox_events(factory)

    assert result["skipped"] >= 1
    fresh = async_sessionmaker(db_session.bind, class_=AsyncSession, expire_on_commit=False)
    async with fresh() as s:
        stored = await s.get(OutboxEvent, event.id)
        assert stored.status == OutboxStatus.DEAD_LETTER
