"""OutboxEvent model - transactional outbox pattern."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base, UUIDMixin


class OutboxEvent(UUIDMixin, Base):
    """Transactional outbox event.

    Persisted atomically with the state change that produces it, then
    processed by background workers. Supports idempotent processing and
    dead-letter handling.
    """

    __tablename__ = "outbox_events"

    # Event identity
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    aggregate_id: Mapped[UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    aggregate_type: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Payload and processing
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)

    # Idempotency
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Scheduling
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_outbox_status_scheduled", "status", "scheduled_for"),
        Index("ix_outbox_idempotency_key", "idempotency_key", unique=True,
              postgresql_where=sql_text("idempotency_key IS NOT NULL")),
    )

    def __repr__(self) -> str:
        return f"<OutboxEvent {self.event_type} status={self.status}>"
