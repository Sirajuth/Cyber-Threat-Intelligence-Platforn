"""Claim ledger, claim-to-evidence links, contradictions, and gaps (§7-§10)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class ResearchClaim(TimestampMixin, UUIDMixin, Base):
    """A canonical claim in the claim ledger (§7).

    Claims are deterministic first; AI-proposed claims remain ``proposed`` until
    reconciled against the evidence packet and reviewed.
    """

    __tablename__ = "research_claims"

    execution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_executions.id", ondelete="CASCADE"), nullable=False
    )
    claim_id: Mapped[str] = mapped_column(String(40), nullable=False)
    state: Mapped[str] = mapped_column(String(30), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    attribution: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Reported/suspected attribution must not become confirmed.
    attribution_confirmed: Mapped[bool] = mapped_column(default=False, nullable=False)
    confidence: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Column named to avoid the reserved 'metadata' attribute on Declarative classes.
    extra_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)

    __table_args__ = (
        Index("ix_research_claim_exec_id", "execution_id", "claim_id", unique=True),
        Index("ix_research_claim_state", "state"),
    )


class ClaimEvidenceLink(Base):
    """A typed claim-to-evidence link (§8).

    Link kinds: SUPPORTS, CONTRADICTS, QUALIFIES, CONTEXT, SOURCE_OF_CLAIM.
    """

    __tablename__ = "research_claim_evidence_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_claims.id", ondelete="CASCADE"), nullable=False
    )
    evidence_packet_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_evidence_packets.id", ondelete="CASCADE"), nullable=False
    )
    link_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_claim_link_claim_evidence_kind", "claim_id", "evidence_packet_id", "link_kind",
              unique=True),
    )


class ResearchContradiction(TimestampMixin, UUIDMixin, Base):
    """A detected contradiction between claims/evidence (§9)."""

    __tablename__ = "research_contradictions"

    execution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_executions.id", ondelete="CASCADE"), nullable=False
    )
    contradiction_id: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_state: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False)

    __table_args__ = (
        Index("ix_research_contradiction_exec", "execution_id", "contradiction_id", unique=True),
    )


class ResearchInformationGap(TimestampMixin, UUIDMixin, Base):
    """A detected information gap (§10)."""

    __tablename__ = "research_information_gaps"

    execution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_executions.id", ondelete="CASCADE"), nullable=False
    )
    gap_id: Mapped[str] = mapped_column(String(40), nullable=False)
    gap_type: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    importance: Mapped[str] = mapped_column(String(20), default="MEDIUM", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False)

    __table_args__ = (
        Index("ix_research_gap_exec", "execution_id", "gap_id", unique=True),
    )


class SourceCoverage(Base):
    """Source-coverage metrics for an execution (§11)."""

    __tablename__ = "research_source_coverage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    execution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_executions.id", ondelete="CASCADE"), nullable=False
    )
    eligible_evidence_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    selected_evidence_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    independent_publishers: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    authoritative_sources: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    date_range_coverage: Mapped[str | None] = mapped_column(String(255), nullable=True)
    limitations: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_research_coverage_exec", "execution_id", unique=True),
    )
