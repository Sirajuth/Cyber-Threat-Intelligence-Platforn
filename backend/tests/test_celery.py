"""Background task registration tests."""

from __future__ import annotations

from app.workers.celery_app import celery_app


def test_celery_app_created():
    assert celery_app.main == "cti_platform"


def test_outbox_task_registered():
    registry = celery_app.tasks
    assert "app.workers.tasks.process_outbox_events" in registry


def test_beat_schedule_configured():
    schedule = celery_app.conf.beat_schedule
    assert "process-outbox-events" in schedule


def test_concurrency_is_low():
    # Resource-aware (Milestone 2 §22): single worker with concurrency 1.
    assert celery_app.conf.worker_concurrency == 1
