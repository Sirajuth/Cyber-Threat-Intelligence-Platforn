"""Canonical advisories with versioned content and source references (Milestone 4)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class Advisory(TimestampMixin, UUIDMixin, Base):
    """A canonical security advisory identified by (publisher, advisory_id)."""

    __tablename__ = "advisories"

    publisher: Mapped[str] = mapped_column(String(255), nullable=False)
    advisory_id: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    advisory_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    canonical_vulnerability_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vulnerabilities.id", ondelete="SET NULL"), nullable=True
    )
    review_state: Mapped[str] = mapped_column(String(30), default="pending_review", nullable=False)

    __table_args__ = (
        Index("ix_advisories_publisher_id", "publisher", "advisory_id", unique=True),
        Index("ix_advisories_status", "status"),
        Index("ix_advisories_review", "review_state"),
    )


class AdvisoryVersion(UUIDMixin, Base):
    """An immutable version of advisory content (§versioned advisory content)."""

    __tablename__ = "advisory_versions"

    advisory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisories.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    raw_content: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_advisory_versions_advisory_ver", "advisory_id", "version", unique=True),
    )


class AdvisorySourceReference(UUIDMixin, Base):
    """A source reference linking an advisory to its origin or related article."""

    __tablename__ = "advisory_source_references"

    advisory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisories.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    article_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_advisory_src_advisory", "advisory_id"),
    )
