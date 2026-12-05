"""Indicators and article indicator observations (§14.3)."""

from __future__ import annotations

from datetime import datetime
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class Indicator(TimestampMixin, UUIDMixin, Base):
    """A normalized indicator candidate (§14.3).

    Stores the normalized value separately from the observed/defanged form.
    Not labeled malicious without evidence or human confirmation.
    """

    __tablename__ = "indicators"

    indicator_type: Mapped[str] = mapped_column(String(20), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(1024), nullable=False)
    review_state: Mapped[str] = mapped_column(String(30), default="pending_review", nullable=False)
    first_observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        # One normalized indicator per type.
        Index("ix_indicator_type_value", "indicator_type", "normalized_value", unique=True),
        Index("ix_indicator_type", "indicator_type"),
        Index("ix_indicator_review", "review_state"),
    )


class ArticleIndicatorObservation(UUIDMixin, Base):
    """An observation of an indicator within an article (§14.3).

    Preserves the original observed form (including defanged) separately from
    the normalized candidate on the Indicator.
    """

    __tablename__ = "article_indicator_observations"

    indicator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("indicators.id", ondelete="CASCADE"), nullable=False
    )
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    observed_value: Mapped[str] = mapped_column(String(1024), nullable=False)
    appeared_defanged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    context: Mapped[str | None] = mapped_column(String(240), nullable=True)
    article_field: Mapped[str] = mapped_column(String(30), nullable=False)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    confidence_band: Mapped[str] = mapped_column(String(20), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        # Idempotency: same indicator + article + observed form = one observation.
        Index("ix_indicator_obs_indicator_article", "indicator_id", "article_id",
              "observed_value", unique=True),
        Index("ix_indicator_obs_article", "article_id"),
    )

