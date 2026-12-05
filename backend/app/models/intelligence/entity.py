"""Canonical intelligence entities and aliases (§12, §13)."""

from __future__ import annotations

import uuid
from sqlalchemy import Boolean, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class IntelligenceEntity(TimestampMixin, UUIDMixin, Base):
    """A canonical intelligence entity (§12).

    Similar normalized names do NOT auto-merge; merge_state/redirect_to_id
    support safe, explicit merging only.
    """

    __tablename__ = "intelligence_entities"

    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_state: Mapped[str] = mapped_column(String(30), default="candidate", nullable=False)
    # Safe merge support: point to a canonical entity if merged.
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intelligence_entities.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    extra_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)

    __table_args__ = (
        # One active canonical entity per (type, normalized_name). Merged/inactive
        # records are excluded so a canonical entity can absorb duplicates safely.
        Index("ix_entity_type_norm", "entity_type", "normalized_name", unique=True,
              postgresql_where=text("is_active")),
        Index("ix_entity_type", "entity_type"),
        Index("ix_entity_verification", "verification_state"),
    )


class EntityAlias(TimestampMixin, UUIDMixin, Base):
    """An alias for a canonical entity (§13).

    The same alias text may map to different entity types; uniqueness is scoped
    to (entity_id, normalized_alias, alias_type) rather than globally unique.
    """

    __tablename__ = "entity_aliases"

    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("intelligence_entities.id", ondelete="CASCADE"), nullable=False
    )
    alias_text: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(512), nullable=False)
    alias_type: Mapped[str] = mapped_column(String(30), nullable=False)
    language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verification_state: Mapped[str] = mapped_column(String(20), default="unverified", nullable=False)

    __table_args__ = (
        Index("ix_alias_entity_norm", "entity_id", "normalized_alias", "alias_type",
              unique=True),
        # Efficient normalized lookup for deterministic alias matching.
        Index("ix_alias_normalized", "normalized_alias"),
    )
