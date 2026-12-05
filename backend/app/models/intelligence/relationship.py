"""Conservative relationship observations (§17)."""

from __future__ import annotations

import uuid
from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class RelationshipObservation(TimestampMixin, UUIDMixin, Base):
    """An evidence-backed relationship observation (§17).

    Created only from conservative explicit patterns. Qualifiers (confirmed,
    reported, suspected, denied, unknown) are preserved. No graph database.
    """

    __tablename__ = "relationship_observations"

    subject_entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("intelligence_entities.id", ondelete="CASCADE"), nullable=False
    )
    predicate: Mapped[str] = mapped_column(String(40), nullable=False)
    object_entity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intelligence_entities.id", ondelete="SET NULL"), nullable=True
    )
    object_text: Mapped[str] = mapped_column(String(512), nullable=False)
    qualifier: Mapped[str | None] = mapped_column(String(30), nullable=True)
    source_article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    evidence_span: Mapped[str] = mapped_column(String(240), nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(40), nullable=False)
    rule_set_version: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence_band: Mapped[str] = mapped_column(String(20), nullable=False)
    review_state: Mapped[str] = mapped_column(String(30), nullable=False)

    __table_args__ = (
        # Idempotency: same subject/predicate/object/article combination.
        Index("ix_rel_subj_pred_obj_article", "subject_entity_id", "predicate",
              "object_text", "source_article_id", unique=True),
        Index("ix_rel_object", "object_entity_id"),
        Index("ix_rel_predicate", "predicate"),
        Index("ix_rel_review", "review_state"),
    )
