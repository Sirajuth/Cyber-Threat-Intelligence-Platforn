"""Article classification results and evidence (§9, §10)."""

from __future__ import annotations

import uuid
from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class ArticleClassification(TimestampMixin, UUIDMixin, Base):
    """A deterministic multi-label classification result for an article (§9).

    At most one primary per article; zero or more secondary. Stores the rule
    score (a rule score, not a measured probability) and confidence band.
    """

    __tablename__ = "article_classifications"

    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    confidence_band: Mapped[str] = mapped_column(String(20), nullable=False)
    taxonomy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    rule_set_version: Mapped[int] = mapped_column(Integer, nullable=False)
    processing_revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    review_state: Mapped[str] = mapped_column(String(30), nullable=False)

    __table_args__ = (
        # One classification per (article, category) per processing revision.
        Index("ix_article_class_article_category", "article_id", "category",
              "processing_revision", unique=True),
        Index("ix_article_class_primary", "article_id", "is_primary"),
        Index("ix_article_class_category", "category"),
        Index("ix_article_class_review", "review_state"),
    )


class ClassificationEvidence(UUIDMixin, Base):
    """Evidence backing a classification result (§9).

    Stores a bounded text span (not full article text) with the matched rule,
    field, and weight contribution.
    """

    __tablename__ = "classification_evidence"

    classification_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("article_classifications.id", ondelete="CASCADE"), nullable=False
    )
    rule_id: Mapped[str] = mapped_column(String(100), nullable=False)
    pattern_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    article_field: Mapped[str] = mapped_column(String(30), nullable=False)
    text_span: Mapped[str] = mapped_column(String(240), nullable=False)
    weight_contribution: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_negative: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    extra: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    __table_args__ = (
        Index("ix_classification_evidence_class", "classification_id"),
    )
