"""Article-to-entity mentions (§16)."""

from __future__ import annotations

import uuid
from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class ArticleEntityMention(TimestampMixin, UUIDMixin, Base):
    """An observed mention of an entity (or candidate) in an article (§16).

    entity_id is nullable for unresolved candidates. Repeated processing must
    not create duplicate mentions; linking to a canonical entity preserves the
    original mention and records the linkage.
    """

    __tablename__ = "article_entity_mentions"

    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intelligence_entities.id", ondelete="SET NULL"), nullable=True
    )
    observed_text: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_text: Mapped[str] = mapped_column(String(512), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    start_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    article_field: Mapped[str] = mapped_column(String(30), nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(40), nullable=False)
    rule_set_version: Mapped[int] = mapped_column(Integer, nullable=False)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    confidence_band: Mapped[str] = mapped_column(String(20), nullable=False)
    review_state: Mapped[str] = mapped_column(String(30), nullable=False)

    __table_args__ = (
        # Idempotency: same article + normalized text + type + field = one mention.
        Index("ix_mention_article_norm", "article_id", "normalized_text", "entity_type",
              "article_field", unique=True),
        Index("ix_mention_entity", "entity_id"),
        Index("ix_mention_review", "review_state"),
    )
