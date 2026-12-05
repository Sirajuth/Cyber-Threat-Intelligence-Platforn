"""ReportTemplateVersion model - immutable version history for report templates.

Material changes to a template create a new version; prior versions are never
overwritten, so documents generated from them remain reproducible (§4, §9).
Report generation snapshots a specific immutable version via
``template_version_id`` on the report and document revision.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDMixin


class ReportTemplateVersion(UUIDMixin, Base):
    """An immutable version of a report template."""

    __tablename__ = "report_template_versions"

    template_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("report_templates.id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)

    # Immutable content snapshot for this version.
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    sections: Mapped[list] = mapped_column(JSONB, nullable=False)
    formatting: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    approval_workflow: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    template_state: Mapped[str] = mapped_column(String(30), nullable=False, default="active")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_template_version_unique", "template_id", "version", unique=True),
    )

    def __repr__(self) -> str:
        return f"<ReportTemplateVersion template={self.template_id} v{self.version}>"
