"""ReportDocumentRevision model - immutable generated-document revisions (§9).

A document revision preserves everything needed to audit and reproduce one
generated DOCX: the generation identity, the research/template versions it was
built from, the renderer version, the input snapshot fingerprint, and the output
checksum and storage location. A prior generated document revision is never
overwritten; explicit regeneration creates a new revision.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDMixin


class ReportDocumentRevision(UUIDMixin, Base):
    """One immutable generated document revision for a report."""

    __tablename__ = "report_document_revisions"

    report_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reports.id", ondelete="CASCADE"),
        nullable=False,
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False)

    # Deterministic generation identity (§10). Unique; never a Celery task ID.
    generation_identity: Mapped[str] = mapped_column(String(64), nullable=False)

    # Lineage frozen at generation time.
    research_revision_id: Mapped[UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    template_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    template_version: Mapped[int] = mapped_column(Integer, nullable=False)
    renderer_version: Mapped[str] = mapped_column(String(40), nullable=False)
    report_type: Mapped[str] = mapped_column(String(100), nullable=False)
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    document_revision: Mapped[int] = mapped_column(Integer, nullable=False)

    # Input snapshot fingerprint (validated synthesis + evidence + config).
    input_snapshot_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)

    # Output artifact metadata.
    output_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_count_estimate: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Generation lifecycle.
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    validation: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    validation_detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Frozen provider/model metadata for the source research execution (no creds).
    provider_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_report_doc_rev_report_rev", "report_id", "revision", unique=True),
        Index("ix_report_doc_rev_identity", "generation_identity", unique=True),
        Index("ix_report_doc_rev_status", "status"),
    )

    def __repr__(self) -> str:
        return f"<ReportDocumentRevision report={self.report_id} rev={self.revision} {self.status}>"
