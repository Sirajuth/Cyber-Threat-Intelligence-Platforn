"""CollectionJob model - history of collection runs."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import CollectionTrigger


class CollectionJob(UUIDMixin, TimestampMixin, Base):
    """A single collection run for a source (execution entity).

    Renamed conceptually to 'collection run' in Milestone 2. Records aggregate
    outcome statistics for one execution against a source. Individual HTTP
    attempts are tracked in CollectionAttempt.
    """

    __tablename__ = "collection_jobs"

    source_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )

    # Idempotency identity (prevents duplicate concurrent runs for same source)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Scheduling metadata
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Timing
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    trigger: Mapped[str] = mapped_column(String(50), default=CollectionTrigger.MANUAL, nullable=False)

    # Result statistics
    items_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    exact_duplicates: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Structured error code (e.g., 'HTTP_TIMEOUT', 'SSRF_BLOCKED', 'PARSE_ERROR')
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Deprecated fields (retained for compatibility with existing tests)
    # New code should use items_created, items_updated, exact_duplicates
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    items_discovered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_new: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_duplicate: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_collection_jobs_idempotency", "idempotency_key",
              unique=True, postgresql_where=text("idempotency_key IS NOT NULL")),
    )

    def __repr__(self) -> str:
        return f"<CollectionJob source={self.source_id} status={self.status}>"
