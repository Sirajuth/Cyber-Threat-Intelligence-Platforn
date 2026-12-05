"""Idempotent advisory/vulnerability ingestion with conflict preservation (§9-§20).

Pure persistence logic. Source priority selects display values; it never deletes
lower-priority observations. Conflicts are recorded, not collapsed.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.advisories.advisory import (
    Advisory,
    AdvisorySourceReference,
    AdvisoryVersion,
)
from app.models.advisories.affected import AffectedProduct, CvssRecord, CweReference
from app.models.advisories.vulnerability import (
    Vulnerability,
    VulnerabilitySourceObservation,
)
from app.services.advisory.canonical import (
    VersionExpression,
    canonicalize_cve,
    validate_cvss,
)

logger = structlog.get_logger(__name__)

# Documented source priority (§18). Lower number = higher priority for the fact
# owned by that source. Priority never deletes lower-priority observations.
SOURCE_PRIORITY = {
    "vendor": 1,
    "cisa_kev": 2,
    "nvd": 3,
    "cert": 4,
    "vendor_research": 5,
    "secondary": 6,
    "article": 7,
    "unknown": 8,
}


def source_priority(source_type: str) -> int:
    return SOURCE_PRIORITY.get(source_type, SOURCE_PRIORITY["unknown"])


def content_hash(payload: dict | str | None) -> str | None:
    if payload is None:
        return None
    if not isinstance(payload, str):
        import json

        payload = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass
class VulnerabilityObservation:
    """Input for a single source observation about a vulnerability."""

    cve_id: str
    source_type: str
    external_id: str | None = None
    severity: str | None = None
    exploitation_state: str | None = None
    description: str | None = None
    observed_at: datetime | None = None
    cvss_records: list[dict] = field(default_factory=list)  # {version,score,vector,severity}
    cwe_ids: list[str] = field(default_factory=list)
    affected_products: list[dict] = field(default_factory=list)  # {vendor,product,affected,fixed,cpe}


async def get_or_create_vulnerability(
    session: AsyncSession, *, cve_id: str
) -> Vulnerability:
    """Idempotently get or create a canonical vulnerability (§7)."""
    cve = canonicalize_cve(cve_id)
    existing = (await session.execute(
        select(Vulnerability).where(Vulnerability.cve_id == cve)
    )).scalar_one_or_none()
    if existing is not None:
        return existing
    vuln = Vulnerability(cve_id=cve)
    session.add(vuln)
    await session.flush()
    return vuln


async def record_vulnerability_observation(
    session: AsyncSession,
    *,
    observation: VulnerabilityObservation,
) -> tuple[Vulnerability, bool]:
    """Record a source observation; returns (vulnerability, observation_created).

    Idempotent on (vulnerability, source_type, external_id). Applies source
    priority to select canonical display values without deleting observations.
    """
    vuln = await get_or_create_vulnerability(session, cve_id=observation.cve_id)

    existing = (await session.execute(
        select(VulnerabilitySourceObservation).where(
            VulnerabilitySourceObservation.vulnerability_id == vuln.id,
            VulnerabilitySourceObservation.source_type == observation.source_type,
            VulnerabilitySourceObservation.external_id == observation.external_id,
        )
    )).scalar_one_or_none()

    if existing is not None:
        return vuln, False

    session.add(VulnerabilitySourceObservation(
        vulnerability_id=vuln.id,
        source_type=observation.source_type,
        external_id=observation.external_id,
        severity=observation.severity,
        exploitation_state=observation.exploitation_state,
        description=observation.description,
        observed_at=observation.observed_at or datetime.now(timezone.utc),
    ))

    # CVSS records: preserve all by (version, source); validate conservatively.
    for cvss in observation.cvss_records:
        version = str(cvss.get("version", "")).strip()
        try:
            score = float(cvss["score"])
        except (KeyError, TypeError, ValueError):
            continue
        vector = cvss.get("vector")
        validation = validate_cvss(version, score, vector)
        if not validation.valid:
            logger.warning("invalid_cvss_skipped", cve=vuln.cve_id, reason=validation.reason)
            continue
        dup = (await session.execute(
            select(CvssRecord).where(
                CvssRecord.vulnerability_id == vuln.id,
                CvssRecord.cvss_version == version,
                CvssRecord.source_type == observation.source_type,
            )
        )).scalar_one_or_none()
        if dup is None:
            session.add(CvssRecord(
                vulnerability_id=vuln.id, cvss_version=version, score=score,
                severity=cvss.get("severity") or validation.severity,
                vector_string=vector, source_type=observation.source_type,
            ))

    # CWE references (idempotent per vuln+cwe+source).
    for cwe in observation.cwe_ids:
        cwe = cwe.upper()
        dup = (await session.execute(
            select(CweReference).where(
                CweReference.vulnerability_id == vuln.id,
                CweReference.cwe_id == cwe,
                CweReference.source_type == observation.source_type,
            )
        )).scalar_one_or_none()
        if dup is None:
            session.add(CweReference(
                vulnerability_id=vuln.id, cwe_id=cwe, source_type=observation.source_type,
            ))

    # Affected products: preserve raw version expressions verbatim (§10).
    for product in observation.affected_products:
        affected = _version_expr(product.get("affected"))
        fixed = _version_expr(product.get("fixed"))
        session.add(AffectedProduct(
            vulnerability_id=vuln.id, source_type=observation.source_type,
            vendor=product.get("vendor"), product=product.get("product", "unknown"),
            affected_version_expression=affected.raw,
            fixed_version_expression=fixed.raw if fixed.raw else None,
            cpe_expression=product.get("cpe"),
        ))

    await session.flush()
    await _apply_source_priority(session, vuln=vuln)
    return vuln, True


def _version_expr(raw: str | None) -> VersionExpression:
    from app.services.advisory.canonical import parse_version_expression

    return parse_version_expression(raw)


async def _apply_source_priority(session: AsyncSession, *, vuln: Vulnerability) -> None:
    """Select canonical display values using documented source priority (§18).

    Never deletes observations. If sources conflict on severity/exploitation, the
    canonical field records the highest-priority value; conflicts remain visible
    via the observation rows.
    """
    observations = (await session.execute(
        select(VulnerabilitySourceObservation).where(
            VulnerabilitySourceObservation.vulnerability_id == vuln.id
        )
    )).scalars().all()
    if not observations:
        return

    def best(attr: str):
        ranked = [o for o in observations if getattr(o, attr)]
        if not ranked:
            return None
        ranked.sort(key=lambda o: source_priority(o.source_type))
        return getattr(ranked[0], attr)

    vuln.default_severity = best("severity")
    vuln.default_exploitation_state = best("exploitation_state")
    # Description: prefer highest-priority non-null.
    desc = best("description")
    if desc:
        vuln.description = desc

    # Default CVSS: highest-priority v3, falling back to any.
    cvss_rows = (await session.execute(
        select(CvssRecord).where(CvssRecord.vulnerability_id == vuln.id)
    )).scalars().all()
    if cvss_rows:
        def cvss_key(r: CvssRecord):
            return (source_priority(r.source_type), 0 if r.cvss_version.startswith("3") else 1)
        best_cvss = min(cvss_rows, key=cvss_key)
        vuln.default_cvss_v3_score = best_cvss.score

    await session.flush()
