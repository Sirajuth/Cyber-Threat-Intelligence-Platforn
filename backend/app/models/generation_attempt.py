"""GenerationAttempt model - tracks background generation/processing attempts."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDMixin


class GenerationAttempt(UUIDMixin, Base):
    """Record of a single processing attempt (report/research generation).

    Supports idempotent at-least-once delivery: workers record attempts,
    avoid re-processing completed generations, and handle repeated delivery.
    """

    __tablename__ = "generation_attempts"

    report_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("reports.id", ondelete="CASCADE"), nullable=True
    )
    research_task_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("research_tasks.id", ondelete="CASCADE"), nullable=True
    )

    # Celery task tracking
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    status: Mapped[str] = mapped_column(String(50), default="started", nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Milestone 6 — renderer provenance and sanitized error code (§9, §10).
    renderer_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    document_revision_id: Mapped[UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    __table_args__ = (
        Index("ix_generation_attempt_celery_task", "celery_task_id"),
    )

    def __repr__(self) -> str:
        return f"<GenerationAttempt attempt={self.attempt_number} status={self.status}>"
