"""Strict ResearchSynthesis structured-output validation and reconciliation (§18, §19).

Validates a proposed ResearchSynthesis object (deterministic or AI-proposed)
against the immutable evidence packet, claim ledger, and citation registry.
AI output is *not* canonical fact: unknown IDs/citations cause rejection, and
unsupported factual claims are dropped while analytical assessments stay typed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SCHEMA_VERSION = "1.0"

# Prompt-injection markers treated as data, never as instructions (§17).
_INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "disregard the above",
    "you are now",
    "system prompt",
    "</system>",
    "<system>",
    "override your instructions",
)


def contains_prompt_injection(text: str | None) -> bool:
    """Return True if untrusted text contains a prompt-injection marker (§17).

    Detection is conservative: matched text is treated as data and stripped from
    any provider prompt; it never changes control flow.
    """
    if not text:
        return False
    low = text.lower()
    return any(marker in low for marker in _INJECTION_MARKERS)


def sanitize_for_prompt(text: str | None, max_len: int = 1200) -> str:
    """Return a bounded, injection-neutralized excerpt safe to place in a prompt."""
    if not text:
        return ""
    sanitized = text
    for marker in _INJECTION_MARKERS:
        sanitized = sanitized.replace(marker, "[filtered]")
    return " ".join(sanitized.split())[:max_len]


@dataclass
class ValidationResult:
    """Outcome of strict structured-output validation (§18)."""

    valid: bool
    synthesis: dict
    warnings: list[str] = field(default_factory=list)
    rejected_findings: int = 0


def validate_research_synthesis(
    proposed: dict,
    *,
    evidence_citation_keys: set[str],
    evidence_ids: set[str],
    valid_claim_ids: set[str],
    research_revision_id: str,
) -> ValidationResult:
    """Strictly validate a proposed ResearchSynthesis against known registries (§18-§19).

    Reconciliation rules:
    - Unknown evidence_id  -> dropped (warning), finding retained only if it has
      other valid grounding.
    - Unknown claim_id     -> dropped (warning).
    - Unknown citation_key -> dropped (warning).
    - Analytical assessments stay explicitly typed and never become fact.
    - Reported/suspected attribution is not converted to confirmed.
    """
    warnings: list[str] = []
    rejected = 0

    if not isinstance(proposed, dict):
        return ValidationResult(False, {}, ["proposed synthesis is not an object"])

    out = dict(proposed)
    out["schema_version"] = SCHEMA_VERSION
    out["research_revision_id"] = research_revision_id

    # Executive overview.
    overview = out.get("executive_overview") or {}
    out["executive_overview"] = {
        "text": str(overview.get("text", "")),
        "citation_keys": [k for k in overview.get("citation_keys", []) if _keep_citation(k, evidence_citation_keys, warnings)],
    }

    # Key findings.
    valid_findings = []
    for finding in out.get("key_findings", []) or []:
        claim_ids = [c for c in finding.get("claim_ids", []) if _keep_claim(c, valid_claim_ids, warnings)]
        evidence_ids = [e for e in finding.get("evidence_ids", []) if _keep_evidence(e, evidence_ids, warnings)]
        citation_keys = [k for k in finding.get("citation_keys", []) if _keep_citation(k, evidence_citation_keys, warnings)]
        if not claim_ids and not evidence_ids and not citation_keys:
            rejected += 1
            warnings.append(f"finding '{finding.get('title', '')[:40]}' had no valid grounding; rejected")
            continue
        finding = dict(finding)
        finding["claim_ids"] = claim_ids
        finding["evidence_ids"] = evidence_ids
        finding["citation_keys"] = citation_keys
        conf = str(finding.get("confidence", "INSUFFICIENT")).upper()
        finding["confidence"] = conf if conf in {"HIGH", "MEDIUM", "LOW", "INSUFFICIENT"} else "INSUFFICIENT"
        valid_findings.append(finding)
    out["key_findings"] = valid_findings

    # Analytical assessments must stay typed (never fact).
    assessments = []
    for a in out.get("analytical_assessments", []) or []:
        a = dict(a)
        a["type"] = "ANALYTICAL_ASSESSMENT"
        a["claim_ids"] = [c for c in a.get("claim_ids", []) if _keep_claim(c, valid_claim_ids, warnings)]
        a["citation_keys"] = [k for k in a.get("citation_keys", []) if _keep_citation(k, evidence_citation_keys, warnings)]
        assessments.append(a)
    out["analytical_assessments"] = assessments

    out["citation_keys"] = [
        k for k in out.get("citation_keys", []) if _keep_citation(k, evidence_citation_keys, warnings)
    ]
    out["validation_warnings"] = warnings

    return ValidationResult(True, out, warnings, rejected)


def _keep_citation(key: str, valid: set[str], warnings: list[str]) -> bool:
    if key in valid:
        return True
    warnings.append(f"unknown citation key dropped: {key}")
    return False


def _keep_claim(claim_id: str, valid: set[str], warnings: list[str]) -> bool:
    if claim_id in valid:
        return True
    warnings.append(f"unknown claim_id dropped: {claim_id}")
    return False


def _keep_evidence(evidence_id: str, valid: set[str], warnings: list[str]) -> bool:
    if evidence_id in valid:
        return True
    warnings.append(f"unknown evidence_id dropped: {evidence_id}")
    return False
