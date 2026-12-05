"""ResearchTask model - intelligence research requests with dedup."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class ResearchTask(UUIDMixin, TimestampMixin, Base):
    """A research task. Deduplicated by canonical research fingerprint."""

    __tablename__ = "research_tasks"

    # Research parameters
    research_type: Mapped[str] = mapped_column(String(50), nullable=False)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    geographic_scope: Mapped[str | None] = mapped_column(String(100), nullable=True)
    date_range_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    date_range_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    research_depth: Mapped[str] = mapped_column(String(20), default="standard", nullable=False)
    source_scope: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    # Canonical fingerprint for dedup (PROMPT.md section 6.3)
    research_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)

    # Execution state (separate from approval state - see PROMPT.md section 5)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Results
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Refresh tracking
    parent_task_id: Mapped[UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    refresh_requested: Mapped[bool] = mapped_column(default=False, nullable=False)

    __table_args__ = (
        Index("ix_research_fingerprint_status", "research_fingerprint", "status"),
        Index("ix_research_fingerprint_unique", "research_fingerprint", unique=True),
    )

    def __repr__(self) -> str:
        return f"<ResearchTask type={self.research_type} topic={self.topic[:40]}>"
