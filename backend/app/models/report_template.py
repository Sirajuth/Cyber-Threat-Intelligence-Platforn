"""ReportTemplate model - versioned report templates."""

from __future__ import annotations

from sqlalchemy import Boolean, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class ReportTemplate(UUIDMixin, TimestampMixin, Base):
    """A report template with configurable sections and formatting."""

    __tablename__ = "report_templates"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    report_type: Mapped[str] = mapped_column(String(100), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Template configuration
    sections: Mapped[list] = mapped_column(JSONB, nullable=False)
    formatting: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Default template flag (one default per type+language)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Approval workflow for reports using this template (PROMPT.md section 5)
    approval_workflow: Mapped[str] = mapped_column(
        String(50), default="review_required", nullable=False
    )

    # Lifecycle status (§11): draft / active / retired / invalid.
    template_state: Mapped[str] = mapped_column(
        String(30), default="active", nullable=False
    )

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_template_type_lang_default", "report_type", "language", "is_default"),
    )

    def __repr__(self) -> str:
        return f"<ReportTemplate {self.name} v{self.version}>"
