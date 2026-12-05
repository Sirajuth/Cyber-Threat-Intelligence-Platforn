"""CollectionAttempt model - individual HTTP/parse attempts within a run."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDMixin
from app.models.enums import AttemptStatus


class CollectionAttempt(UUIDMixin, Base):
    """A single processing attempt within a collection run.

    Records one HTTP request/response cycle (including redirects) or a parse
    operation. Multiple attempts may exist per URL across retries and across
    multiple runs.
    """

    __tablename__ = "collection_attempts"

    collection_job_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("collection_jobs.id", ondelete="CASCADE"), nullable=False
    )

    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(50), default=AttemptStatus.PENDING, nullable=False)

    # URL tracking
    requested_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    # HTTP response metadata
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    response_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redirect_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Timing
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Error tracking
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retryable: Mapped[bool] = mapped_column(Integer, default=0, nullable=False)  # bool stored as int

    __table_args__ = (
        Index("ix_collection_attempts_job", "collection_job_id", "attempt_number"),
    )

    def __repr__(self) -> str:
        return f"<CollectionAttempt job={self.collection_job_id} #{self.attempt_number} status={self.status}>"
