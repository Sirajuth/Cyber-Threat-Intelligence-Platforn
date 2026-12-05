"""DuplicateCandidate model - similarity-based duplicate candidate relationships."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base, UUIDMixin
from app.models.enums import DuplicateReviewState


class DuplicateCandidate(UUIDMixin, Base):
    """A similarity-based duplicate candidate relationship between two articles.

    Candidates are stored for review, not automatically merged. Canonical pair
    ordering (article_a_id < article_b_id) ensures A-B and B-A do not create
    separate records.
    """

    __tablename__ = "duplicate_candidates"

    # Canonical pair ordering: article_a_id < article_b_id (enforced by app)
    article_a_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    article_b_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )

    # Similarity metadata
    method: Mapped[str] = mapped_column(String(50), nullable=False)  # simhash, minhash, shingles
    score: Mapped[float] = mapped_column(nullable=False)
    review_state: Mapped[str] = mapped_column(
        String(50), default=DuplicateReviewState.PENDING, nullable=False
    )

    # Review tracking
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)

    __table_args__ = (
        Index("ix_duplicate_candidates_pair", "article_a_id", "article_b_id", "method",
              unique=True),
        Index("ix_duplicate_candidates_review_state", "review_state"),
    )

    def __repr__(self) -> str:
        return f"<DuplicateCandidate a={self.article_a_id} b={self.article_b_id} score={self.score:.3f}>"
