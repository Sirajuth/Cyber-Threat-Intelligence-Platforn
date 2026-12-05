"""Article model - collected intelligence articles with dedup fingerprinting."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class Article(UUIDMixin, TimestampMixin, Base):
    """A collected article. Deduplicated by normalized URL and content fingerprint.

    Independent reporting of the same incident by different publishers remains
    separate evidence records (different url_fingerprint).
    """

    __tablename__ = "articles"

    source_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources.id", ondelete="SET NULL"), nullable=True
    )

    # URLs (canonical, normalized, and original for provenance)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    canonical_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Publisher/author metadata (only populated when source provides it)
    author: Mapped[str | None] = mapped_column(String(512), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Content (Foundation `content` retained for backward compatibility; new code
    # uses excerpt + normalized_text). Milestone 2 does not drop existing columns.
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    # raw extracted excerpt, normalized text
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    word_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)

    # Dedup fingerprints (database-level uniqueness - see PROMPT.md §10)
    url_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Processing state ( Foundation classification fields retained for compat )
    category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="new", nullable=False)

    # Structured intelligence metadata (only from source; never AI-inferred)
    threat_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    affected_organization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    affected_country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    industry_sector: Mapped[str | None] = mapped_column(String(100), nullable=True)
    associated_malware: Mapped[str | None] = mapped_column(String(255), nullable=True)
    threat_actor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attack_techniques: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    mitre_references: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    cve_identifiers: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    # Timestamps (publication time separate from discovery time)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Additional flexible metadata (column named to avoid reserved 'metadata')
    extra_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)

    __table_args__ = (
        Index("ix_articles_url_fingerprint", "url_fingerprint", unique=True,
              postgresql_where=text("url_fingerprint IS NOT NULL")),
        # content_fingerprint is NOT unique: identical content may legitimately
        # appear at different URLs (syndication). Deduplication is handled at
        # the application/service layer with provenance preserved via observations.
        Index("ix_articles_content_fingerprint", "content_fingerprint",
              postgresql_where=text("content_fingerprint IS NOT NULL")),
        Index("ix_articles_category", "category"),
        Index("ix_articles_published_at", "published_at"),
    )

    def __repr__(self) -> str:
        return f"<Article {self.title[:50]}>"
