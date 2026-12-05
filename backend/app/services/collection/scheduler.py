"""Scheduled collection selection (Milestone 2 §17).

Selects enabled sources that are due and creates idempotent collection runs.
Pause-recovery: after a long InstaBox pause, at most ONE overdue run per eligible
source is created (never one per missed interval), and next_collection_time is
advanced to the next future slot to avoid a catch-up burst.

Note: scheduled collection cannot run while the InstaBox machine is paused; the
scheduler simply has no work to do (sources become due when it resumes).
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import CollectionTrigger, SourceStatus
from app.models.source import Source
from app.services.collection.runner import create_run

logger = structlog.get_logger(__name__)

# Small jitter added to the next-collection time to prevent synchronized bursts.
JITTER_FRACTION = 0.1  # +/-10% of the interval


def _aware_utc(value: datetime | None) -> datetime | None:
    """Normalize a datetime to aware UTC (canonical timezone).

    PostgreSQL returns tz-aware values; SQLite (test env) returns naive values
    that represent UTC. Treating naive values as UTC keeps comparisons consistent
    across both backends without weakening the canonical-UTC rule.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _compute_next_collection(
    *,
    interval_minutes: int,
    now: datetime,
    base: datetime | None = None,
) -> datetime:
    """Compute the next collection time deterministically with limited jitter."""
    interval = timedelta(minutes=interval_minutes)
    reference = base or now
    # If reference is in the past (e.g. after a pause), schedule from now.
    effective = reference if reference > now else now
    jitter = timedelta(seconds=random.uniform(0, interval.total_seconds() * JITTER_FRACTION))
    return effective + interval + jitter


async def select_due_sources_and_create_runs(
    session_factory=None,
) -> dict[str, int]:
    """Create collection runs for enabled sources that are due."""
    if session_factory is None:
        from app.db.session import get_session_factory

        session_factory = get_session_factory()

    now = datetime.now(timezone.utc)
    created_count = 0
    skipped = 0

    async with session_factory() as session:
        result = await session.execute(
            select(Source).where(Source.enabled.is_(True))
        )
        sources = result.scalars().all()

        for source in sources:
            # Respect paused/disabled sources (§17).
            if source.status in (SourceStatus.PAUSED, SourceStatus.DISABLED):
                skipped += 1
                continue

            # Only feed/website sources are scheduled. MANUAL sources are populated
            # via manual entry and have no target URL (§17).
            if source.source_type not in ("rss", "atom", "website"):
                skipped += 1
                continue

            # Skip sources with no target URL so the scheduler never creates a run
            # destined to fail with NO_TARGET_URL (e.g. manual intake sources).
            has_target = (
                (source.feed_url or source.base_url)
                if source.source_type in ("rss", "atom")
                else source.base_url
            )
            if not has_target:
                skipped += 1
                continue

            next_time = _aware_utc(source.next_collection_time)
            last_time = _aware_utc(source.last_collected_at)

            if next_time is None and last_time is None:
                # Never collected: due now.
                due = True
            elif next_time is not None:
                due = next_time <= now
            else:
                due = True

            if not due:
                skipped += 1
                continue

            # Deterministic schedule slot: the interval bucket this run belongs to.
            slot = f"{source.id}:{now.strftime('%Y-%m-%dT%H')}"
            run, was_created = await create_run(
                session,
                source=source,
                trigger=CollectionTrigger.SCHEDULED,
                slot=slot,
                scheduled_for=now,
            )
            if was_created:
                created_count += 1
                # Advance next_collection_time to a FUTURE slot (pause recovery:
                # never one run per missed interval).
                source.next_collection_time = _compute_next_collection(
                    interval_minutes=source.collection_interval_minutes,
                    now=now,
                )
            else:
                skipped += 1

        await session.commit()

    logger.info("schedule_collections_complete", created=created_count, skipped=skipped)
    return {"created": created_count, "skipped": skipped}
