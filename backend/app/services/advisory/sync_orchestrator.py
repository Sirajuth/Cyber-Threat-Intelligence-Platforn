"""Advisory synchronization run orchestration (Milestone 4 §19-§22).

Idempotent run lifecycle: identity = (kind, scope) + attempt. Pending/processing
requests return the existing run; completed return the result unless refresh;
failed runs can be retried. Checkpoints are persisted in PostgreSQL. Bounded
catch-up: at most one overdue run per connector after a long pause.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.advisories.sync import SyncCheckpoint, SyncRun
from app.models.enums import SyncKind, SyncStatus
from app.models.outbox_event import OutboxEvent

logger = structlog.get_logger(__name__)

# Bounded catch-up: after a long InstaBox pause, at most one overdue run per
# connector is created (never one per missed interval).
MIN_SYNC_INTERVAL = timedelta(minutes=30)


async def create_sync_run(
    session: AsyncSession,
    *,
    kind: SyncKind,
    scope: str | None = None,
    refresh: bool = False,
) -> tuple[SyncRun, bool]:
    """Create a sync run idempotently and persist its outbox event atomically
    (§19, §20).

    Returns (run, created). The SyncRun row and its OutboxEvent are committed
    together by the caller's transaction; the outbox dispatcher (beat) then
    enqueues the corresponding Celery task. The API never calls apply_async
    directly, keeping the transactional outbox boundary intact and making the
    ordinary tests independent of a live broker.
    """
    existing = (await session.execute(
        select(SyncRun)
        .where(SyncRun.kind == kind, SyncRun.scope == scope)
        .order_by(SyncRun.attempt.desc())
        .limit(1)
    )).scalar_one_or_none()

    if existing is not None and not refresh:
        if existing.status in (SyncStatus.PENDING, SyncStatus.RUNNING):
            return existing, False
        if existing.status == SyncStatus.COMPLETED:
            return existing, False
        if existing.status == SyncStatus.FAILED:
            # Failed run retried with the same identity: reuse the run, bump
            # attempt, and re-enqueue via the outbox (matches the M2 collection
            # retry convention and §19 "failed request can be retried safely").
            existing.status = SyncStatus.PENDING
            existing.attempt += 1
            existing.started_at = None
            existing.completed_at = None
            existing.error_code = None
            existing.error_summary = None
            await session.flush()
            _emit_outbox(session, existing)
            return existing, True

    attempt = (existing.attempt + 1) if existing else 1
    run = SyncRun(
        kind=kind, scope=scope, status=SyncStatus.PENDING, attempt=attempt,
    )
    session.add(run)
    await session.flush()
    _emit_outbox(session, run)
    return run, True


def _emit_outbox(session: AsyncSession, run: SyncRun) -> None:
    """Persist the outbox event for a sync run (§20). Idempotency key derived
    from the run identity so duplicate dispatch never double-enqueues."""
    session.add(OutboxEvent(
        event_type="advisory.sync",
        aggregate_id=run.id,
        aggregate_type="advisory_sync_run",
        payload={"run_id": str(run.id), "kind": run.kind, "scope": run.scope},
        idempotency_key=f"advisory-sync-outbox:{run.id}",
    ))


async def claim_sync_run(session: AsyncSession, *, run_id) -> SyncRun | None:
    """Claim a pending sync run for processing (§19)."""
    run = await session.get(SyncRun, run_id)
    if run is None or run.status != SyncStatus.PENDING:
        return None
    run.status = SyncStatus.RUNNING
    run.started_at = datetime.now(timezone.utc)
    await session.flush()
    # Commit the claim so the RUNNING state is durable and visible to other
    # sessions (API reads, stale-run reconciliation) while the connector works.
    await session.commit()
    return run


async def complete_sync_run(
    session: AsyncSession,
    *,
    run: SyncRun,
    metrics: dict,
) -> None:
    """Mark a sync run completed with metrics (§19)."""
    # Re-fetch: the connector commits mid-run, which expires the ORM instance.
    run = await session.get(SyncRun, run.id)
    if run is None:
        return
    run.status = SyncStatus.COMPLETED
    run.completed_at = datetime.now(timezone.utc)
    # Connectors return "seen"/"created"/"updated"/"failed"; map to the run's
    # items_* columns (§19).
    run.items_seen = int(metrics.get("items_seen", metrics.get("seen", 0)))
    run.items_created = int(metrics.get("items_created", metrics.get("created", 0)))
    run.items_updated = int(metrics.get("items_updated", metrics.get("updated", 0)))
    run.items_failed = int(metrics.get("items_failed", metrics.get("failed", 0)))
    # Terminal state must be durable; the connector's work is already committed.
    await session.commit()


async def fail_sync_run(
    session: AsyncSession,
    *,
    run: SyncRun,
    error_code: str,
    error_summary: str,
) -> None:
    """Mark a sync run failed with a sanitized summary (§19)."""
    run = await session.get(SyncRun, run.id)
    if run is None:
        return
    run.status = SyncStatus.FAILED
    run.completed_at = datetime.now(timezone.utc)
    run.error_code = error_code
    run.error_summary = error_summary[:2000]
    await session.commit()


async def get_checkpoint(session: AsyncSession, *, kind: SyncKind, scope: str | None) -> SyncCheckpoint | None:
    """Load a persisted checkpoint (§19, §22)."""
    return (await session.execute(
        select(SyncCheckpoint).where(
            SyncCheckpoint.kind == kind, SyncCheckpoint.scope == scope
        )
    )).scalar_one_or_none()


async def save_checkpoint(
    session: AsyncSession,
    *,
    kind: SyncKind,
    scope: str | None,
    cursor: str | None = None,
    page_index: int | None = None,
    completed: bool = False,
) -> None:
    """Persist a resumable checkpoint in PostgreSQL (§19, §22)."""
    existing = await get_checkpoint(session, kind=kind, scope=scope)
    if existing is not None:
        existing.cursor = cursor
        existing.page_index = page_index
        existing.completed = completed
        await session.flush()
        return
    session.add(SyncCheckpoint(
        kind=kind, scope=scope, cursor=cursor, page_index=page_index, completed=completed
    ))
    await session.flush()


async def select_due_sync_connectors(
    session: AsyncSession,
    *,
    now: datetime | None = None,
) -> list[SyncKind]:
    """Return connectors due for a scheduled run, bounded for catch-up (§22).

    At most one overdue run per connector after resume; a connector with an
    in-flight or recently-completed run is skipped.
    """
    now = now or datetime.now(timezone.utc)
    due: list[SyncKind] = []
    for kind in (SyncKind.CISA_KEV,):
        latest = (await session.execute(
            select(SyncRun).where(SyncRun.kind == kind)
            .order_by(SyncRun.created_at.desc()).limit(1)
        )).scalar_one_or_none()
        if latest is None:
            due.append(kind)
            continue
        if latest.status in (SyncStatus.PENDING, SyncStatus.RUNNING):
            continue
        if latest.created_at and (now - latest.created_at) < MIN_SYNC_INTERVAL:
            continue
        due.append(kind)
    return due
