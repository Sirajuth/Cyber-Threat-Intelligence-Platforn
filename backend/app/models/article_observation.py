"""ArticleObservation model - provenance tracking for article sightings."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base, TimestampMixin, UUIDMixin


class ArticleObservation(UUIDMixin, TimestampMixin, Base):
    """A single sighting of an article by a source within a collection run.

    Repeated discoveries of the same article update this record (last_seen_at,
    observation_count) rather than creating duplicate article rows. Different
    sources observing the same article create separate observations.
    """

    __tablename__ = "article_observations"

    article_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources.id", ondelete="SET NULL"), nullable=True
    )
    collection_job_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("collection_jobs.id", ondelete="SET NULL"), nullable=True
    )

    # Where/how it was observed
    observed_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    feed_entry_id: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Observation tracking
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    observation_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Source-specific metadata (feed-specific fields, provider hints)
    source_metadata: Mapped[dict | None] = mapped_column("source_metadata", JSONB, nullable=True)

    __table_args__ = (
        Index("ix_article_observations_article", "article_id"),
        Index("ix_article_observations_source", "source_id"),
    )

    def __repr__(self) -> str:
        return f"<ArticleObservation article={self.article_id} source={self.source_id} count={self.observation_count}>"
