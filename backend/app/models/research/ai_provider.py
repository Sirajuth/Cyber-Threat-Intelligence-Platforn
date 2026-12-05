"""Runtime-configurable AI provider profile (Milestone 5 §1, §2, §13).

A provider profile holds non-secret, runtime-editable configuration. Credentials
are never stored here (or anywhere in the database): the profile stores only a
validated ``credential_reference`` resolved from server-side environment at
execution time.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDMixin


class AIProviderProfile(UUIDMixin, Base):
    """A provider-agnostic AI provider configuration profile.

    Only one profile may be ``active_for_new_runs`` at a time. Changing the active
    profile affects new research executions only; each execution freezes its own
    immutable snapshot.
    """

    __tablename__ = "ai_provider_profiles"

    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    adapter_type: Mapped[str] = mapped_column(String(40), nullable=False)
    base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_identifier: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Reference to a server-side environment secret (e.g. AI_SECRET_PRIMARY).
    # Never a secret value itself.
    credential_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    active_for_new_runs: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    request_timeout_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    maximum_output_tokens: Mapped[int] = mapped_column(Integer, default=2048, nullable=False)
    default_temperature: Mapped[float] = mapped_column(Float, default=0.2, nullable=False)
    # Explicit allowlist of safe optional generation parameters.
    safe_parameters: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Capability flags (structured output, JSON mode, tool use, etc.).
    capability_flags: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Data-policy acknowledgements (e.g. evidence may be sent to provider).
    data_policy_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_health_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    last_health_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_ai_provider_active", "active_for_new_runs"),
        Index("ix_ai_provider_adapter", "adapter_type"),
    )

    def __repr__(self) -> str:
        return f"<AIProviderProfile {self.display_name} adapter={self.adapter_type}>"
