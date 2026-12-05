"""Patch availability and workaround/mitigation records (Milestone 4)."""

from __future__ import annotations

import uuid
from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class PatchInfo(TimestampMixin, UUIDMixin, Base):
    """Patch availability observed for a vulnerability (§patch availability).

    Never auto-applied; records only what a source stated.
    """

    __tablename__ = "patch_info"

    vulnerability_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vulnerabilities.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    available: Mapped[bool] = mapped_column(nullable=False)
    fixed_version_expression: Mapped[str | None] = mapped_column(Text, nullable=True)
    patch_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_patch_vuln_source", "vulnerability_id", "source_type"),
    )


class MitigationInfo(TimestampMixin, UUIDMixin, Base):
    """A workaround or mitigation record (§workaround and mitigation)."""

    __tablename__ = "mitigation_info"

    vulnerability_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vulnerabilities.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)  # workaround | mitigation
    description: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        Index("ix_mitigation_vuln_kind", "vulnerability_id", "kind"),
    )
