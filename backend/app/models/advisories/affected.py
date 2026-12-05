"""Affected products, CVSS records, CWE and CPE observations (Milestone 4)."""

from __future__ import annotations

import uuid
from sqlalchemy import Float, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class AffectedProduct(TimestampMixin, UUIDMixin, Base):
    """An affected product/version configuration tied to a vulnerability.

    Raw version expressions are preserved verbatim; no automatic interpretation
    or range solving is performed (§affected products and versions).
    """

    __tablename__ = "affected_products"

    vulnerability_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vulnerabilities.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    vendor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    product: Mapped[str] = mapped_column(String(255), nullable=False)
    # Verbatim affected-version expression as supplied by the source.
    affected_version_expression: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Verbatim fixed-version expression, if the source provided one.
    fixed_version_expression: Mapped[str | None] = mapped_column(Text, nullable=True)
    cpe_expression: Mapped[str | None] = mapped_column(String(512), nullable=True)

    __table_args__ = (
        Index("ix_affected_vuln_product", "vulnerability_id", "vendor", "product"),
    )


class CvssRecord(TimestampMixin, UUIDMixin, Base):
    """A CVSS score attributed to a specific source and version (§CVSS provenance).

    Conflicting scores from different sources are each preserved; none is
    silently promoted to "the" score.
    """

    __tablename__ = "cvss_records"

    vulnerability_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vulnerabilities.id", ondelete="CASCADE"), nullable=False
    )
    cvss_version: Mapped[str] = mapped_column(String(10), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str | None] = mapped_column(String(30), nullable=True)
    vector_string: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    __table_args__ = (
        Index("ix_cvss_vuln_version_source", "vulnerability_id", "cvss_version", "source_type",
              unique=True),
        Index("ix_cvss_version", "cvss_version"),
    )


class CweReference(TimestampMixin, UUIDMixin, Base):
    """A CWE weakness reference observed for a vulnerability (§CWE)."""

    __tablename__ = "cwe_references"

    vulnerability_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vulnerabilities.id", ondelete="CASCADE"), nullable=False
    )
    cwe_id: Mapped[str] = mapped_column(String(20), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)

    __table_args__ = (
        Index("ix_cwe_vuln_cwe_source", "vulnerability_id", "cwe_id", "source_type", unique=True),
    )


class CpeReference(TimestampMixin, UUIDMixin, Base):
    """A CPE expression observed for a vulnerability (§CPE where supplied)."""

    __tablename__ = "cpe_references"

    vulnerability_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vulnerabilities.id", ondelete="CASCADE"), nullable=False
    )
    cpe_expression: Mapped[str] = mapped_column(String(512), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    required: Mapped[bool] = mapped_column(Float, nullable=True)

    __table_args__ = (
        Index("ix_cpe_vuln_expr_source", "vulnerability_id", "cpe_expression", "source_type",
              unique=True),
    )
