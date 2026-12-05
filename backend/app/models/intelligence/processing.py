"""Article processing runs with deterministic identity (§19, §20)."""

from __future__ import annotations

from datetime import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class ArticleProcessingRun(TimestampMixin, UUIDMixin, Base):
    """A processing run for an article (§19/§20).

    Identity derived from article + content fingerprint + taxonomy/rule/pipeline
    versions. Never the Celery task ID. Repeated requests with the same identity
    reuse the existing result; failed runs can be retried; rule updates create a
    new revision. Superseded results are retained for traceability.
    """

    __tablename__ = "article_processing_runs"

    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    processing_identity: Mapped[str] = mapped_column(String(64), nullable=False)
    content_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    taxonomy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    classification_rule_set_version: Mapped[int] = mapped_column(Integer, nullable=False)
    extraction_rule_set_version: Mapped[int] = mapped_column(Integer, nullable=False)
    pipeline_version: Mapped[int] = mapped_column(Integer, nullable=False)
    processing_revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    state: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result_counts: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    __table_args__ = (
        # Idempotency: one run per (article, identity, revision).
        Index("ix_proc_identity_revision", "article_id", "processing_identity",
              "processing_revision", unique=True),
        Index("ix_proc_state", "state"),
        Index("ix_proc_article", "article_id"),
    )
