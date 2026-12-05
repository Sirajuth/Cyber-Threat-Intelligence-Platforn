"""Sync runs and persisted checkpoints (Milestone 4 §sync jobs, runs, checkpoints)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, func, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class SyncRun(TimestampMixin, UUIDMixin, Base):
    """A synchronization run for KEV/NVD/vendor intake (§sync runs and attempts).

    Identity is deterministic from (kind, scope) plus a monotonic attempt; the
    Celery task ID is never the business identity.
    """

    __tablename__ = "advisory_sync_runs"

    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    scope: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    items_seen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    __table_args__ = (
        Index("ix_sync_runs_kind_status", "kind", "status"),
        Index("ix_sync_runs_kind_attempt", "kind", "scope", "attempt", unique=True),
    )


class SyncCheckpoint(Base):
    """A persisted resumable checkpoint for a bounded sync (§checkpoints).

    Enables NVD pagination to resume without re-fetching processed pages.
    """

    __tablename__ = "advisory_sync_checkpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    scope: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cursor: Mapped[str | None] = mapped_column(String(512), nullable=True)
    page_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_sync_ckpt_kind_scope", "kind", "scope", unique=True),
    )
