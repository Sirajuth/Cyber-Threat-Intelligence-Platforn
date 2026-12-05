"""Deterministic ResearchSynthesis generation (§12, §4 contract).

Produces the canonical ResearchSynthesis schema **without AI** from the frozen
evidence packet, claim ledger, contradictions, gaps, and coverage. The same schema
is emitted by AI-assisted synthesis, enabling strict structured-output validation.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models.enums import (
    Confidence,
    DatePrecision,
    GapStatus,
    ResolutionState,
)
from app.models.research.claims import (
    ResearchClaim,
    ResearchContradiction,
    ResearchInformationGap,
    SourceCoverage,
)
from app.models.research.evidence import EvidencePacket

SCHEMA_VERSION = "1.0"


def _confidence_for_claim(claim: ResearchClaim) -> str:
    """Map a claim state to a synthesis confidence band (deterministic)."""
    return {
        "confirmed": Confidence.HIGH,
        "corroborated": Confidence.HIGH,
        "reported": Confidence.MEDIUM,
        "disputed": Confidence.LOW,
        "unconfirmed": Confidence.LOW,
        "analytical_assessment": Confidence.LOW,
        "unknown": Confidence.INSUFFICIENT,
    }.get(claim.state, Confidence.INSUFFICIENT)


def build_deterministic_synthesis(
    *,
    research_revision_id: str,
    language: str,
    topic: str,
    evidence: list[EvidencePacket],
    claims: list[ResearchClaim],
    contradictions: list[ResearchContradiction],
    gaps: list[ResearchInformationGap],
    coverage: SourceCoverage | None,
) -> dict:
    """Generate the canonical ResearchSynthesis dict without AI (§12, §4)."""
    citation_keys = [e.citation_key for e in evidence]
    claim_ids_by_key = {c.claim_id: c for c in claims}

    def _all_claim_ids(items: list[str]) -> list[str]:
        return [c for c in items if c in claim_ids_by_key]

    key_findings = []
    for claim in sorted(claims, key=lambda c: c.claim_id):
        if claim.state in ("rejected", "superseded"):
            continue
        key_findings.append({
            "finding_id": f"FND-{claim.claim_id[-3:] if claim.claim_id[-3:].isdigit() else '000'}",
            "title": (claim.text[:120] if claim.text else claim.claim_id),
            "text": claim.text,
            "claim_ids": [claim.claim_id],
            "evidence_ids": [],  # linked via ClaimEvidenceLink, filled by caller
            "citation_keys": [],  # filled by caller from evidence links
            "confidence": _confidence_for_claim(claim),
        })

    timeline = []
    for evidence_item in evidence:
        if evidence_item.published_at:
            timeline.append({
                "occurred_at": evidence_item.published_at.isoformat(),
                "date_precision": DatePrecision.DAY,
                "description": evidence_item.title or evidence_item.citation_key,
                "claim_ids": [],
                "evidence_ids": [str(evidence_item.id)],
                "citation_keys": [evidence_item.citation_key],
            })
    timeline.sort(key=lambda t: t["occurred_at"])

    return {
        "schema_version": SCHEMA_VERSION,
        "research_revision_id": research_revision_id,
        "language": language,
        "title": topic,
        "executive_overview": {
            "text": (
                f"Deterministic synthesis of {len(evidence)} evidence items and "
                f"{len(claims)} claims for topic '{topic}'."
            ),
            "citation_keys": citation_keys[:10],
        },
        "key_findings": key_findings,
        "timeline": timeline,
        "entities": [],
        "vulnerabilities": [],
        "contradictions": [
            {
                "contradiction_id": c.contradiction_id,
                "description": c.description,
                "claim_ids": [],
                "evidence_ids": [],
                "resolution_state": (
                    ResolutionState.RESOLVED if c.resolution_state == "resolved"
                    else ResolutionState.UNRESOLVED if c.resolution_state == "unresolved"
                    else ResolutionState.OPEN
                ),
            }
            for c in contradictions
        ],
        "information_gaps": [
            {
                "gap_id": g.gap_id,
                "gap_type": g.gap_type,
                "description": g.description,
                "importance": g.importance,
                "status": g.status,
            }
            for g in gaps
        ],
        "analytical_assessments": [],
        "recommended_considerations": [],
        "source_coverage": {
            "eligible_evidence_count": coverage.eligible_evidence_count if coverage else len(evidence),
            "selected_evidence_count": coverage.selected_evidence_count if coverage else len(evidence),
            "independent_publishers": coverage.independent_publishers if coverage else 0,
            "authoritative_sources": coverage.authoritative_sources if coverage else 0,
            "date_range_coverage": coverage.date_range_coverage if coverage and coverage.date_range_coverage else "",
            "limitations": coverage.limitations or [] if coverage else [],
        },
        "citation_keys": citation_keys,
        "validation_warnings": [],
        "assumptions": [],
    }
