"""Immutable evidence packets with bounded excerpts and provenance (§5, §6)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDMixin


class EvidencePacket(UUIDMixin, Base):
    """An immutable, frozen evidence packet for a research execution revision.

    Items are bounded excerpts with provenance. Duplicate suppression happens at
    selection time; the packet is frozen once the revision starts synthesis.
    """

    __tablename__ = "research_evidence_packets"

    execution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_executions.id", ondelete="CASCADE"), nullable=False
    )
    item_index: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    source_article_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Bounded excerpt, never full article body.
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reliability_tier: Mapped[str | None] = mapped_column(String(30), nullable=True)
    rank_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    citation_key: Mapped[str] = mapped_column(String(20), nullable=False)
    diversity_group: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_evidence_packet_exec_idx", "execution_id", "item_index", unique=True),
        Index("ix_evidence_packet_citation", "execution_id", "citation_key", unique=True),
        Index("ix_evidence_packet_article", "source_article_id"),
    )
