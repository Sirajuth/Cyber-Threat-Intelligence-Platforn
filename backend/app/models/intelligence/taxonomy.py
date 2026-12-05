"""Versioned intelligence taxonomy and classification rules (§8, §11)."""

from __future__ import annotations

from datetime import datetime
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class IntelligenceTaxonomy(Base):
    """A versioned set of intelligence categories (§8).

    Categories themselves live in code (IntelligenceCategory enum) as the single
    source of truth; this table records which taxonomy versions exist and their
    category lists so classification results can cite the producing version.
    """

    __tablename__ = "intelligence_taxonomies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    categories: Mapped[list] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_taxonomy_version", "version", unique=True),
    )


class ClassificationRuleSet(TimestampMixin, UUIDMixin, Base):
    """A versioned set of classification rules (§11)."""

    __tablename__ = "classification_rule_sets"

    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    taxonomy_version: Mapped[int] = mapped_column(Integer, ForeignKey("intelligence_taxonomies.version"), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    __table_args__ = (
        Index("ix_rule_set_version", "version", "language", unique=True),
    )


class ClassificationRule(TimestampMixin, UUIDMixin, Base):
    """A single deterministic classification rule (§9, §11)."""

    __tablename__ = "classification_rules"

    rule_set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("classification_rule_sets.id", ondelete="CASCADE"), nullable=False
    )
    rule_id: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_category: Mapped[str] = mapped_column(String(50), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    # Structured rule definition: positive_patterns, required_combinations,
    # negative_patterns, field_scope, min_matches, language. Validated in app.
    definition: Mapped[dict] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        Index("ix_classification_rules_set_rule", "rule_set_id", "rule_id", unique=True),
        Index("ix_classification_rules_category", "target_category"),
    )
