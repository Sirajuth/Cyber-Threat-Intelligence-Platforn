"""Source model - intelligence collection sources."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import CollectionTrigger, ReliabilityTier, RobotsPolicy, SourceStatus


class Source(UUIDMixin, TimestampMixin, Base):
    """A configured intelligence collection source.

    Extended in Milestone 2 with operational metadata (feed URL, reliability
    tier, request policy, collection scheduling, error tracking).
    """

    __tablename__ = "sources"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)

    # URLs (base URL for website/API, feed URL for RSS/Atom)
    base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    feed_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Operational state
    status: Mapped[str] = mapped_column(String(50), default=SourceStatus.ACTIVE, nullable=False)
    reliability_tier: Mapped[str] = mapped_column(
        String(50), default=ReliabilityTier.UNKNOWN, nullable=False
    )
    default_language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    robots_policy: Mapped[str] = mapped_column(String(20), default=RobotsPolicy.RESPECT, nullable=False)

    # Request policy (timeout seconds, max response size bytes)
    request_timeout_seconds: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    max_response_size_bytes: Mapped[int] = mapped_column(Integer, default=5 * 1024 * 1024, nullable=False)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Reliability score (0-100; source context, not a truth score)
    reliability_score: Mapped[int] = mapped_column(Integer, default=50, nullable=False)

    # Collection scheduling
    collection_interval_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    next_collection_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Flexible metadata (country, category hints, provider hints)
    config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Collection tracking + error state
    last_collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_error_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        # Justified (Milestone 2 §20): scheduler selects enabled sources that are
        # due; supports efficient "next_collection_time <= now" scans.
        Index("ix_sources_scheduling", "enabled", "next_collection_time"),
    )

    # Backward-compat alias for existing API tests (map to base_url)
    # `url` is a plain property resolving to base_url (website/api) or feed_url
    # (rss/atom). It is NOT a persisted column. The declarative constructor uses
    # setattr, so `Source(source_type="rss", url=...)` maps to feed_url. Never use
    # Source.url in a SQL expression; query base_url/feed_url directly.
    @property
    def url(self) -> str | None:
        if self.source_type in ("rss", "atom"):
            return self.feed_url or self.base_url
        return self.base_url or self.feed_url

    @url.setter
    def url(self, value: str | None) -> None:
        if self.source_type in ("rss", "atom"):
            self.feed_url = value
        else:
            self.base_url = value

    def __repr__(self) -> str:
        return f"<Source {self.name} type={self.source_type}>"
