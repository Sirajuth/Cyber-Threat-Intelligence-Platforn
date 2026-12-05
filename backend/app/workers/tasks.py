"""Background task definitions.

Task bodies for full collection, research execution, and DOCX generation are
deferred milestones. This module establishes task registration, the outbox
processing loop, and generation state management foundations.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.enums import OutboxStatus
from app.models.outbox_event import OutboxEvent
from app.workers.celery_app import celery_app

logger = structlog.get_logger(__name__)
_worker_loop: asyncio.AbstractEventLoop | None = None


def _get_worker_loop() -> asyncio.AbstractEventLoop:
    """Return a persistent event loop for async work in the worker process.

    The async SQLAlchemy engine binds connections to the loop they are first
    used on. Reusing one loop avoids the 'Future attached to a different loop'
    error that occurs when a fresh loop is created per task invocation.
    """
    global _worker_loop
    if _worker_loop is None or _worker_loop.is_closed():
        _worker_loop = asyncio.new_event_loop()
    return _worker_loop


async def _process_pending_outbox_events(
    session_factory: async_sessionmaker | None = None,
) -> dict[str, int]:
    """Process pending outbox events with idempotency and retry limits.

    Returns counts of processed, failed, and skipped events.
    """
    if session_factory is None:
        from app.db.session import get_session_factory

        session_factory = get_session_factory()
    processed = failed = skipped = 0

    async with session_factory() as session:
        now = datetime.now(timezone.utc)
        result = await session.execute(
            select(OutboxEvent).where(
                OutboxEvent.status == OutboxStatus.PENDING,
                (OutboxEvent.scheduled_for.is_(None)) | (OutboxEvent.scheduled_for <= now),
            ).order_by(OutboxEvent.created_at).limit(50)
        )
        events = result.scalars().all()

        for event in events:
            if event.attempts >= event.max_attempts:
                event.status = OutboxStatus.DEAD_LETTER
                skipped += 1
                continue

            # Mark processing for at-least-once delivery semantics.
            event.status = OutboxStatus.PROCESSING
            event.attempts += 1

            try:
                await _dispatch_outbox_event(event)
                event.status = OutboxStatus.COMPLETED
                event.processed_at = now
                processed += 1
            except Exception as exc:  # noqa: BLE001
                logger.warning("outbox_event_failed", event_id=str(event.id), error=str(exc))
                event.last_error = str(exc)
                if event.attempts >= event.max_attempts:
                    event.status = OutboxStatus.DEAD_LETTER
                else:
                    event.status = OutboxStatus.PENDING
                failed += 1

        await session.commit()

    return {"processed": processed, "failed": failed, "skipped": skipped}


async def _dispatch_outbox_event(event: OutboxEvent) -> None:
    """Dispatch a single outbox event to its handler.

    Handlers are registered explicitly. Unknown event types are recorded and
    marked complete to avoid stalling the outbox.
    """
    handlers: dict[str, Any] = {
        "collection.run": _enqueue_collection_run,
        "article.process": _enqueue_article_process,
        "advisory.sync": _enqueue_advisory_sync,
        "report.generate": _enqueue_report_generate,
    }
    handler = handlers.get(event.event_type)
    if handler is None:
        logger.info("outbox_event_no_handler", event_type=event.event_type, event_id=str(event.id))
        return
    # Handlers may be sync (they enqueue via apply_async) or async (they await
    # DB work). Support both so the event is marked COMPLETED after the handler
    # succeeds; `await None` would otherwise raise and mark the event dead_letter.
    result = handler(event.payload)
    if result is not None:
        await result


def _enqueue_collection_run(payload: dict[str, Any]) -> None:
    """Enqueue the Celery collection task from a persisted outbox event (§16 step 8).

    The outbox dispatcher (beat) drains the event and enqueues run_collection.
    run_id (business identity) is passed; the Celery task ID is never the business
    identity.
    """
    run_id = payload.get("run_id")
    if not run_id:
        return
    run_collection.apply_async(args=[run_id])


def _enqueue_article_process(payload: dict[str, Any]) -> None:
    """Enqueue article processing from a persisted outbox event (§20 step 10)."""
    article_id = payload.get("article_id")
    if not article_id:
        return
    process_article_task.apply_async(args=[article_id])


def _enqueue_advisory_sync(payload: dict[str, Any]) -> None:
    """Enqueue an advisory sync run from a persisted outbox event (§20).

    For NVD, the date window is encoded in the run scope as
    ``<start.isoformat()>..<end.isoformat()>`` and carried to the task so retry
    reconstructs the same bounded window.
    """
    run_id = payload.get("run_id")
    if not run_id:
        return
    kind = payload.get("kind")
    if kind == "nvd_cve":
        scope = payload.get("scope") or ""
        if ".." in scope:
            start_iso, end_iso = scope.split("..", 1)
            sync_nvd_window_task.apply_async(args=[run_id, start_iso, end_iso])
            return
        logger.warning("nvd_sync_missing_window", run_id=run_id)
        return
    else:
        sync_cisa_kev_task.apply_async(args=[run_id])


def _enqueue_report_generate(payload: dict[str, Any]) -> None:
    """Enqueue report DOCX rendering from a persisted outbox event (§10).

    report_id (business identity) is passed; the Celery task ID is never the
    business identity. Safe under repeated delivery: render_report() reuses a
    completed document revision.
    """
    report_id = payload.get("report_id")
    if not report_id:
        return
    generate_report_task.apply_async(args=[report_id])


@celery_app.task(name="app.workers.tasks.generate_report", bind=True, max_retries=0)
def generate_report_task(self, report_id: str) -> dict[str, Any]:
    """Render a report DOCX from validated research data (Milestone 6, §4).

    Dispatched by the API via the transactional outbox. Idempotent: a completed
    document revision is returned unchanged; failed renders can be retried.
    """
    from app.services.reports.generator import render_report
    from app.db.session import get_session_factory

    async def _run() -> dict[str, Any]:
        factory = get_session_factory()
        async with factory() as session:
            return await render_report(session, report_id=report_id)

    loop = _get_worker_loop()
    try:
        return loop.run_until_complete(_run())
    except Exception as exc:  # noqa: BLE001
        logger.error("report_generation_error", report_id=report_id, error=str(exc))
        return {"report_id": report_id, "status": "error", "error": str(exc)}


@celery_app.task(name="app.workers.tasks.process_article", bind=True, max_retries=0)
def process_article_task(self, article_id: str) -> dict[str, Any]:
    """Run the deterministic intelligence pipeline for one article (§20).

    Dispatched by the API and by outbox events emitted after collection.
    Idempotent: process_article() reuses completed results and retries failures.
    The Celery task ID is never the business identity (§19).
    """
    from app.services.intelligence.processor import process_article
    from app.db.session import get_session_factory

    async def _run() -> dict[str, Any]:
        factory = get_session_factory()
        async with factory() as session:
            result = await process_article(session, article_id=article_id)
            return {
                "run_id": result.run_id, "state": result.state,
                "revision": result.revision, "reused": result.reused,
                "counts": result.counts,
            }

    loop = _get_worker_loop()
    try:
        return loop.run_until_complete(_run())
    except Exception as exc:  # noqa: BLE001
        logger.error("process_article_error", article_id=article_id, error=str(exc))
        return {"article_id": article_id, "status": "error", "error": str(exc)}


@celery_app.task(name="app.workers.tasks.batch_process_articles", bind=True, max_retries=0)
def batch_process_articles(self, limit: int = 50) -> dict[str, int]:
    """Batch-process unprocessed articles (§20). Bounded batch size for resources."""
    from app.db.session import get_session_factory
    from app.services.intelligence.processor import process_article
    from sqlalchemy import select
    from app.models.article import Article
    from app.models.enums import ArticleStatus

    bounded = max(1, min(int(limit), 200))

    async def _run() -> dict[str, int]:
        factory = get_session_factory()
        processed = reused = failed = 0
        async with factory() as session:
            result = await session.execute(
                select(Article.id)
                .where(Article.status.in_([ArticleStatus.NEW]))
                .order_by(Article.discovered_at.asc())
                .limit(bounded)
            )
            ids = [row[0] for row in result.all()]
        for aid in ids:
            async with factory() as session:
                try:
                    res = await process_article(session, article_id=aid)
                    if res.reused:
                        reused += 1
                    else:
                        processed += 1
                except Exception as exc:  # noqa: BLE001
                    logger.warning("batch_process_article_failed", article_id=str(aid), error=str(exc))
                    failed += 1
        return {"selected": len(ids), "processed": processed, "reused": reused, "failed": failed}

    loop = _get_worker_loop()
    try:
        return loop.run_until_complete(_run())
    except Exception as exc:  # noqa: BLE001
        logger.error("batch_process_error", error=str(exc))
        return {"selected": 0, "error": str(exc)}


@celery_app.task(name="app.workers.tasks.schedule_collections", bind=True, max_retries=0)
def schedule_collections(self) -> dict[str, int]:
    """Periodic scheduler: create due collection runs for enabled sources (§17).

    Idempotent per source+schedule-slot. After a long InstaBox pause, creates at
    most one overdue run per eligible source (never one per missed interval) and
    advances next_collection_time to the next future slot.
    """
    from app.services.collection.scheduler import select_due_sources_and_create_runs

    loop = _get_worker_loop()
    try:
        return loop.run_until_complete(select_due_sources_and_create_runs())
    except Exception as exc:  # noqa: BLE001
        logger.error("schedule_collections_error", error=str(exc))
        return {"created": 0, "error": str(exc)}


@celery_app.task(name="app.workers.tasks.run_collection", bind=True, max_retries=0)
def run_collection(self, run_id: str) -> dict[str, Any]:
    """Execute a collection run (RSS/Atom/HTML/manual) asynchronously.

    Dispatched by the API (URL submission, manual trigger) and by the scheduler.
    The run_id (business identity) is passed explicitly; the Celery task ID is
    never used as business identity (§16). Safe under repeated delivery because
    claim_run() refuses to reprocess completed/actively-running runs.
    """
    from app.services.collection.executor import execute_run

    loop = _get_worker_loop()
    try:
        return loop.run_until_complete(execute_run(run_id))
    except Exception as exc:  # noqa: BLE001
        logger.error("collection_run_error", run_id=run_id, error=str(exc))
        return {"run_id": run_id, "status": "error", "error": str(exc)}


@celery_app.task(name="app.workers.tasks.process_outbox_events", bind=True, max_retries=3)
def process_outbox_events(self) -> dict[str, int]:
    """Periodic task draining the transactional outbox."""
    try:
        from app.db.session import get_session_factory

        loop = _get_worker_loop()
        return loop.run_until_complete(
            _process_pending_outbox_events(get_session_factory())
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("outbox_processing_error", error=str(exc))
        raise self.retry(exc=exc, countdown=30)


@celery_app.task(name="app.workers.tasks.sync_cisa_kev", bind=True, max_retries=0)
def sync_cisa_kev_task(self, run_id: str | None = None) -> dict[str, Any]:
    """Synchronize the CISA KEV catalog (§14, §21).

    Deterministic, fixture-driven in tests. Live smoke test may run after fixture
    tests pass. run_id (business identity) is never the Celery task ID (§20).
    """
    from app.db.session import get_session_factory
    from app.models.enums import SyncKind
    from app.services.advisory.kev_connector import sync_kev_catalog
    from app.services.advisory.sync_orchestrator import (
        claim_sync_run,
        complete_sync_run,
        fail_sync_run,
    )

    async def _run() -> dict[str, Any]:
        factory = get_session_factory()
        async with factory() as session:
            run = None
            if run_id:
                run = await claim_sync_run(session, run_id=run_id)
            try:
                metrics = await sync_kev_catalog(session)
                if run is not None:
                    await complete_sync_run(session, run=run, metrics=metrics)
                return {"status": "completed", "metrics": metrics}
            except Exception as exc:  # noqa: BLE001
                if run is not None:
                    await fail_sync_run(
                        session, run=run, error_code="KEV_SYNC_ERROR",
                        error_summary=str(exc),
                    )
                raise

    loop = _get_worker_loop()
    try:
        return loop.run_until_complete(_run())
    except Exception as exc:  # noqa: BLE001
        logger.error("kev_sync_error", error=str(exc))
        return {"status": "error", "error": str(exc)}


@celery_app.task(name="app.workers.tasks.sync_nvd_window", bind=True, max_retries=0)
def sync_nvd_window_task(self, run_id: str, start: str, end: str) -> dict[str, Any]:
    """Synchronize a bounded NVD date window (§15, §21).

    Bounded by explicit start/end (ISO). Never a full-history download.
    """
    from datetime import datetime

    from app.db.session import get_session_factory
    from app.models.enums import SyncKind
    from app.services.advisory.nvd_connector import NvdWindow, sync_nvd_window
    from app.services.advisory.sync_orchestrator import (
        claim_sync_run,
        complete_sync_run,
        fail_sync_run,
    )

    def _parse(value: str) -> datetime:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    async def _run() -> dict[str, Any]:
        window = NvdWindow(start=_parse(start), end=_parse(end))
        factory = get_session_factory()
        async with factory() as session:
            run = None
            if run_id:
                run = await claim_sync_run(session, run_id=run_id)
            try:
                metrics = await sync_nvd_window(session, window=window)
                if run is not None:
                    await complete_sync_run(session, run=run, metrics=metrics)
                return {"status": "completed", "metrics": metrics}
            except Exception as exc:  # noqa: BLE001
                if run is not None:
                    await fail_sync_run(
                        session, run=run, error_code="NVD_SYNC_ERROR",
                        error_summary=str(exc),
                    )
                raise

    loop = _get_worker_loop()
    try:
        return loop.run_until_complete(_run())
    except Exception as exc:  # noqa: BLE001
        logger.error("nvd_sync_error", error=str(exc))
        return {"status": "error", "error": str(exc)}


@celery_app.task(name="app.workers.tasks.schedule_advisory_sync", bind=True, max_retries=0)
def schedule_advisory_sync(self) -> dict[str, int]:
    """Schedule due advisory sync runs (bounded catch-up, §22)."""
    from app.db.session import get_session_factory
    from app.models.enums import SyncKind
    from app.services.advisory.sync_orchestrator import (
        create_sync_run,
        select_due_sync_connectors,
    )

    async def _run() -> dict[str, int]:
        factory = get_session_factory()
        created = 0
        async with factory() as session:
            due = await select_due_sync_connectors(session)
            for kind in due:
                await create_sync_run(session, kind=kind)
                created += 1
            await session.commit()
        return {"created": created}

    loop = _get_worker_loop()
    try:
        return loop.run_until_complete(_run())
    except Exception as exc:  # noqa: BLE001
        logger.error("schedule_advisory_sync_error", error=str(exc))
        return {"created": 0, "error": str(exc)}
