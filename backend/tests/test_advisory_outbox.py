"""Outbox dispatcher and duplicate-delivery idempotency tests (§27.7)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.advisories.sync import SyncRun
from app.models.enums import SyncKind
from app.models.outbox_event import OutboxEvent
from app.models.advisories.vulnerability import Vulnerability
from app.services.advisory.kev_connector import sync_kev_catalog
from app.services.advisory.sync_orchestrator import create_sync_run

FIXTURES = Path(__file__).parent / "fixtures" / "advisory"


async def test_create_sync_run_emits_outbox(db_session: AsyncSession):
    """Sync run creation persists run + outbox event atomically (§20)."""
    run, created = await create_sync_run(db_session, kind=SyncKind.CISA_KEV)
    await db_session.commit()
    assert created is True

    events = (await db_session.execute(
        select(OutboxEvent).where(OutboxEvent.aggregate_id == run.id)
    )).scalars().all()
    assert len(events) == 1
    assert events[0].event_type == "advisory.sync"
    assert events[0].payload["run_id"] == str(run.id)


async def test_identical_pending_request_reuses_run(db_session: AsyncSession):
    """Identical pending request returns the existing run, no new outbox (§20)."""
    run1, c1 = await create_sync_run(db_session, kind=SyncKind.CISA_KEV)
    run2, c2 = await create_sync_run(db_session, kind=SyncKind.CISA_KEV)
    await db_session.commit()
    assert c1 is True and c2 is False
    assert run1.id == run2.id
    events = (await db_session.execute(
        select(func.count()).select_from(OutboxEvent)
        .where(OutboxEvent.aggregate_id == run1.id))).scalar_one()
    assert events == 1


async def test_completed_run_returns_existing(db_session: AsyncSession):
    run, created = await create_sync_run(db_session, kind=SyncKind.CISA_KEV)
    run.status = "completed"
    await db_session.commit()

    run2, created2 = await create_sync_run(db_session, kind=SyncKind.CISA_KEV)
    assert created2 is False
    assert run2.id == run.id


async def test_explicit_refresh_creates_new_revision(db_session: AsyncSession):
    run1, _ = await create_sync_run(db_session, kind=SyncKind.CISA_KEV)
    run1.status = "completed"
    await db_session.commit()

    run2, created = await create_sync_run(
        db_session, kind=SyncKind.CISA_KEV, refresh=True
    )
    assert created is True
    assert run2.id != run1.id
    assert run2.attempt == run1.attempt + 1


async def test_failed_run_retry_reuses_identity(db_session: AsyncSession):
    """Failed run retried with same identity re-enqueues (§19, §20)."""
    run1, c1 = await create_sync_run(db_session, kind=SyncKind.CISA_KEV)
    run1.status = "failed"
    await db_session.commit()

    run2, c2 = await create_sync_run(db_session, kind=SyncKind.CISA_KEV)
    assert c2 is True  # retry re-enqueues
    assert run2.id == run1.id


async def test_duplicate_kev_delivery_no_duplicate_records(db_session: AsyncSession):
    """Duplicate sync delivery does not duplicate vulnerabilities (§27.7)."""
    raw = (FIXTURES / "kev_valid.json").read_bytes()
    m1 = await sync_kev_catalog(db_session, raw=raw)
    m2 = await sync_kev_catalog(db_session, raw=raw)
    await db_session.commit()
    assert m1["created"] == 2
    assert m2["created"] == 0
    total = (await db_session.execute(
        select(func.count()).select_from(Vulnerability))).scalar_one()
    assert total == 2
