"""Research execution, immutable revisions, and provider/model snapshots (§1, §21)."""

from __future__ import annotations

from datetime import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class ResearchExecution(TimestampMixin, UUIDMixin, Base):
    """An immutable research execution revision for a canonical research task.

    Extends the Foundation ``ResearchTask`` (which owns parameters, fingerprint,
    and refresh semantics). Each execution freezes one provider profile and one
    model for the whole run.
    """

    __tablename__ = "research_executions"

    research_task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_tasks.id", ondelete="CASCADE"), nullable=False
    )
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(30), default="deterministic", nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)

    # Frozen provider/model execution snapshot (§1). Never contains credentials.
    provider_profile_id: Mapped[UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    provider_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    prompt_template_version: Mapped[str | None] = mapped_column(String(30), nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Usage and cost metadata returned by the provider (no secrets).
    usage: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Review / approval workflow.
    review_state: Mapped[str] = mapped_column(String(30), default="pending_review", nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_research_exec_task_rev", "research_task_id", "revision", unique=True),
        Index("ix_research_exec_status", "status"),
        Index("ix_research_exec_review", "review_state"),
    )


class ResearchSynthesisRecord(UUIDMixin, Base):
    """The canonical ResearchSynthesis output stored for an execution (§4, §12)."""

    __tablename__ = "research_synthesis"

    execution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_executions.id", ondelete="CASCADE"), nullable=False
    )
    schema_version: Mapped[str] = mapped_column(String(10), default="1.0", nullable=False)
    synthesis: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="deterministic", nullable=False)
    validation_warnings: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_research_synthesis_exec", "execution_id", unique=True),
    )
