"""Collection run lifecycle: creation (idempotent) + worker execution (§8/§16)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.collection_attempt import CollectionAttempt
from app.models.collection_job import CollectionJob
from app.models.enums import (
    AttemptStatus,
    CollectionStatus,
    CollectionTrigger,
    SourceStatus,
)
from app.models.outbox_event import OutboxEvent
from app.models.source import Source

logger = structlog.get_logger(__name__)

MAX_RUN_ATTEMPTS = 3
STALE_RUN_LEASE_SECONDS = 900  # 15 min; runs stuck in RUNNING past this are recoverable


def run_identity_key(source_id: str, trigger: str, slot: str | None = None) -> str:
    """Canonical idempotency identity for a collection run request.

    The identity is derived from business fields (source + trigger + schedule
    slot), never from a Celery task ID (§16).
    """
    parts = ["collection-run", str(source_id), trigger, slot or "adhoc"]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


async def create_run(
    session: AsyncSession,
    *,
    source: Source,
    trigger: CollectionTrigger,
    slot: str | None = None,
    scheduled_for: datetime | None = None,
    refresh: bool = False,
) -> tuple[CollectionJob, bool]:
    """Create a collection run idempotently and persist an outbox event atomically.

    Returns (run, created). Behavior:
    - Identical pending/processing request -> return existing run (created=False).
    - Completed request -> return existing result unless refresh=True.
    - refresh=True -> create a new run revision.
    Run + outbox event are committed together by the caller's transaction.
    """
    base_key = run_identity_key(str(source.id), trigger, slot)

    # Find the most recent run for this base identity.
    existing_result = await session.execute(
        select(CollectionJob)
        .where(CollectionJob.idempotency_key.like(f"{base_key}%"))
        .order_by(CollectionJob.created_at.desc())
        .limit(1)
    )
    existing = existing_result.scalar_one_or_none()

    if existing is not None and not refresh:
        if existing.status in (CollectionStatus.PENDING, CollectionStatus.RUNNING):
            return existing, False
        if existing.status == CollectionStatus.COMPLETED:
            return existing, False
        # FAILED/CANCELLED without refresh: reuse the same logical run for retry.
        existing.status = CollectionStatus.PENDING
        existing.scheduled_for = scheduled_for
        existing.started_at = None
        existing.completed_at = None
        existing.error_code = None
        existing.error_message = None
        existing.items_discovered = 0
        existing.items_created = 0
        existing.items_updated = 0
        existing.exact_duplicates = 0
        existing.items_failed = 0
        await session.flush()
        _enqueue_outbox(session, existing, source)
        return existing, True

    if existing is not None and refresh:
        # Explicit refresh: create a NEW run with a distinct idempotency key
        # (base + a monotonic sequence) so the unique constraint is satisfied.
        seq_result = await session.execute(
            select(func.count()).select_from(CollectionJob)
            .where(CollectionJob.idempotency_key.like(f"{base_key}%"))
        )
        seq = seq_result.scalar_one()
        idem_key = f"{base_key}:r{seq + 1}"
    else:
        idem_key = base_key

    run = CollectionJob(
        source_id=source.id,
        trigger=trigger,
        status=CollectionStatus.PENDING,
        idempotency_key=idem_key,
        scheduled_for=scheduled_for,
    )
    session.add(run)
    await session.flush()

    session.add(
        OutboxEvent(
            event_type="collection.run",
            aggregate_id=run.id,
            aggregate_type="collection_job",
            payload={"run_id": str(run.id), "source_id": str(source.id)},
            idempotency_key=f"collection-run-outbox:{run.id}",
        )
    )
    return run, True


def _enqueue_outbox(session: AsyncSession, run: CollectionJob, source: Source) -> None:
    session.add(
        OutboxEvent(
            event_type="collection.run",
            aggregate_id=run.id,
            aggregate_type="collection_job",
            payload={"run_id": str(run.id), "source_id": str(source.id)},
            idempotency_key=f"collection-run-outbox:{run.id}:{now_utc().timestamp()}",
        )
    )


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


async def claim_run(session: AsyncSession, *, run_id) -> CollectionJob | None:
    """Claim a pending run for processing, or None if not claimable.

    A run is claimable when it is PENDING, or RUNNING but past the stale lease
    (stale-run recovery, §15). Completed runs are never reprocessed (§16).
    """
    run = await session.get(CollectionJob, run_id)
    if run is None:
        return None
    if run.status == CollectionStatus.COMPLETED:
        return None
    if run.status == CollectionStatus.PENDING:
        run.status = CollectionStatus.RUNNING
        run.started_at = datetime.now(timezone.utc)
        return run
    if run.status == CollectionStatus.RUNNING:
        # Stale-run recovery: reclaim only if the lease has expired.
        started = run.started_at
        if started is None:
            run.started_at = datetime.now(timezone.utc)
            return run
        age = (datetime.now(timezone.utc) - started).total_seconds()
        if age > STALE_RUN_LEASE_SECONDS:
            logger.warning("reclaiming_stale_run", run_id=str(run_id), age_seconds=age)
            run.started_at = datetime.now(timezone.utc)
            return run
        return None  # actively processing elsewhere
    return None


async def start_attempt(
    session: AsyncSession,
    *,
    run: CollectionJob,
    attempt_number: int,
    requested_url: str | None,
) -> CollectionAttempt:
    attempt = CollectionAttempt(
        collection_job_id=run.id,
        attempt_number=attempt_number,
        status=AttemptStatus.RUNNING,
        requested_url=requested_url,
        started_at=datetime.now(timezone.utc),
    )
    session.add(attempt)
    await session.flush()
    return attempt


async def finish_attempt_success(
    session: AsyncSession,
    *,
    attempt: CollectionAttempt,
    final_url: str | None,
    http_status: int | None,
    content_type: str | None,
    size_bytes: int | None,
    duration_ms: int | None,
    redirect_count: int,
) -> None:
    attempt.status = AttemptStatus.SUCCESS
    attempt.final_url = final_url
    attempt.http_status = http_status
    attempt.content_type = content_type
    attempt.response_size_bytes = size_bytes
    attempt.duration_ms = duration_ms
    attempt.redirect_count = redirect_count
    attempt.completed_at = datetime.now(timezone.utc)


async def finish_attempt_failure(
    session: AsyncSession,
    *,
    attempt: CollectionAttempt,
    error_code: str,
    error_message: str,
    retryable: bool,
    final_url: str | None = None,
    http_status: int | None = None,
    content_type: str | None = None,
    size_bytes: int | None = None,
    duration_ms: int | None = None,
    redirect_count: int = 0,
) -> None:
    attempt.status = AttemptStatus.FAILED
    attempt.error_code = error_code
    attempt.error_message = error_message[:2000]
    attempt.retryable = 1 if retryable else 0
    attempt.final_url = final_url
    attempt.http_status = http_status
    attempt.content_type = content_type
    attempt.response_size_bytes = size_bytes
    attempt.duration_ms = duration_ms
    attempt.redirect_count = redirect_count
    attempt.completed_at = datetime.now(timezone.utc)


async def complete_run(
    session: AsyncSession,
    *,
    run: CollectionJob,
    discovered: int,
    created: int,
    updated: int,
    exact_duplicates: int,
    failed: int,
) -> None:
    run.status = CollectionStatus.COMPLETED
    run.completed_at = datetime.now(timezone.utc)
    run.items_discovered = discovered
    run.items_created = created
    run.items_updated = updated
    run.exact_duplicates = exact_duplicates
    run.items_failed = failed


async def fail_run(
    session: AsyncSession,
    *,
    run: CollectionJob,
    error_code: str,
    error_summary: str,
) -> None:
    run.status = CollectionStatus.FAILED
    run.completed_at = datetime.now(timezone.utc)
    run.error_code = error_code
    run.error_message = error_summary[:2000]


async def cancel_run(session: AsyncSession, *, run: CollectionJob) -> bool:
    """Cancel a run if it is in a cancellable state. Returns True if cancelled."""
    if run.status in (CollectionStatus.PENDING,):
        run.status = CollectionStatus.CANCELLED
        run.completed_at = datetime.now(timezone.utc)
        return True
    if run.status == CollectionStatus.RUNNING:
        run.status = CollectionStatus.CANCELLED
        run.completed_at = datetime.now(timezone.utc)
        return True
    return False


async def update_source_after_run(
    session: AsyncSession,
    *,
    source: Source,
    success: bool,
    error_code: str | None = None,
    now: datetime | None = None,
) -> None:
    """Update source operational state after a run (§7).

    A temporary failure degrades but never immediately disables a source.
    """
    now = now or datetime.now(timezone.utc)
    source.last_collected_at = now
    if success:
        source.consecutive_failures = 0
        source.last_error_code = None
        source.last_error_time = None
        if source.status == SourceStatus.DEGRADED:
            source.status = SourceStatus.ACTIVE
    else:
        source.consecutive_failures = (source.consecutive_failures or 0) + 1
        source.last_error_code = error_code
        source.last_error_time = now
        if source.status == SourceStatus.ACTIVE and source.consecutive_failures >= 1:
            source.status = SourceStatus.DEGRADED
