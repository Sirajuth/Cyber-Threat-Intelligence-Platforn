"""Report model - generated reports with approval workflow."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class Report(UUIDMixin, TimestampMixin, Base):
    """A generated report document with separate execution and approval states."""

    __tablename__ = "reports"

    research_task_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("research_tasks.id", ondelete="SET NULL"), nullable=True
    )
    template_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("report_templates.id", ondelete="RESTRICT"), nullable=False
    )
    # Specific immutable template version this report is bound to (§4, §9).
    template_version_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    template_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Report identity
    report_type: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)

    # Execution state (PROMPT.md section 5)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    document_revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Approval state (separate from execution)
    approval_status: Mapped[str] = mapped_column(
        String(50), default="not_required", nullable=False
    )
    reviewed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Unique generation identity for dedup (PROMPT.md section 6.4)
    generation_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)

    # Generated document
    file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Report content metadata
    reporting_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reporting_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    publication_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Structured content sections
    content: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    statistics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # References
    source_references: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    # Milestone 6 — classification/handling markings and publication state (§9).
    classification_marking: Mapped[str | None] = mapped_column(String(100), nullable=True)
    handling_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    publication_state: Mapped[str] = mapped_column(
        String(30), default="unpublished", nullable=False
    )
    # Deterministic generation identity (§10); distinct from the legacy
    # generation_fingerprint retained for backward compatibility.
    generation_identity: Mapped[str | None] = mapped_column(String(64), nullable=True)
    human_document_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_report_generation_fingerprint", "generation_fingerprint"),
        Index("ix_report_type_language", "report_type", "language"),
        Index("ix_report_generation_identity", "generation_identity", unique=True,
              postgresql_where=text("generation_identity IS NOT NULL")),
        Index("ix_report_publication_state", "publication_state"),
    )

    def __repr__(self) -> str:
        return f"<Report {self.title[:50]} status={self.status}>"
