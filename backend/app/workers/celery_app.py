"""Celery application configuration.

Single worker process with low concurrency for resource-constrained environments
(PROMPT.md sections 7.4 and 13.6).
"""

from __future__ import annotations

from celery import Celery

from app.config import get_settings


def create_celery_app() -> Celery:
    """Build the Celery application."""
    settings = get_settings()

    app = Celery(
        "cti_platform",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["app.workers.tasks"],
    )

    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        # Concurrency 1 by default (Milestone 2 §22); raise only if measurements justify.
        worker_concurrency=1,
        worker_prefetch_multiplier=1,
        task_acks_late=True,
        worker_max_tasks_per_child=100,
        task_track_started=True,
        task_time_limit=600,
        task_soft_time_limit=540,
        broker_connection_retry_on_startup=True,
        # Beat schedule (tasks registered; scheduling is light in the foundation).
        beat_schedule={
            "process-outbox-events": {
                "task": "app.workers.tasks.process_outbox_events",
                "schedule": 30.0,
            },
            "schedule-collections": {
                "task": "app.workers.tasks.schedule_collections",
                "schedule": 60.0,
            },
            # Advisory sync scheduling (Milestone 4 §22). UTC; bounded catch-up.
            # CISA KEV sync daily; NVD sync scheduled conservatively via the same
            # scheduler (at most one overdue run per connector after resume).
            "schedule-advisory-sync": {
                "task": "app.workers.tasks.schedule_advisory_sync",
                "schedule": 3600.0,
            },
        },
    )

    return app


celery_app = create_celery_app()
