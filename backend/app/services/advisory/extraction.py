"""Deterministic advisory extraction from collected articles (§16, §17).

Conservative, rule/regex-based. Produces candidates with review states; it never
asserts an advisory, vendor advisory, or affected-version range with certainty.
Uncertain parses are preserved as raw phrases + unresolved candidates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.models.enums import ConfidenceBand, ReviewState
from app.services.advisory.canonical import extract_cve_ids

# Shared CWE pattern (single source of truth with vulnerability extraction).
_CWE_RE = re.compile(r"\bCWE-\d{1,4}\b")


@dataclass
class AdvisoryCandidate:
    """A conservative advisory candidate extracted from an article (§16)."""

    suggested_publisher: str | None = None
    suggested_advisory_id: str | None = None
    cves: list[str] = field(default_factory=list)
    vendor: str | None = None
    product: str | None = None
    affected_version_phrases: list[str] = field(default_factory=list)
    fixed_version_phrases: list[str] = field(default_factory=list)
    patch_available_phrases: list[str] = field(default_factory=list)
    workaround_phrases: list[str] = field(default_factory=list)
    cvss_vectors: list[str] = field(default_factory=list)
    cwe_ids: list[str] = field(default_factory=list)
    exploitation_phrases: list[str] = field(default_factory=list)
    is_likely_vendor_advisory: bool = False
    confidence_band: str = ConfidenceBand.LOW
    review_state: str = ReviewState.PENDING_REVIEW
    evidence_spans: list[str] = field(default_factory=list)


# Vendor advisory identifier patterns (vendor prefix + number).
_ADVISORY_ID_RES = [
    re.compile(r"\b(CVE-\d{4}-\d{4,7})\b"),
    re.compile(r"\b(VEN-\d{4}-\d{3,6})\b"),
    re.compile(r"\b(SA\d{2}-\d{2,4})\b"),
    re.compile(r"\b(ESA-\d{4}-\d{2,3})\b"),
    re.compile(r"\b(CERT[A-Z]*-\d{2,4})\b"),
]

_CVSS_VECTOR_RE = re.compile(r"\bCVSS:(?:2\.0|3\.0|3\.1|4\.0)/[A-Za-z0-9:/.]+\b")

# Signals that an article is a vendor/authority advisory rather than secondary news.
_VENDOR_SIGNALS = (
    r"\bsecurity advisory\b", r"\badvisory\b", r"\bsecurity bulletin\b",
    r"\bpatch (?:now|available|released)\b", r"\bsoftware update\b",
    r"\bwe (?:have )?(?:released|published)\b", r"\bour (?:product|software)\b",
    r"\bresponsible disclosure\b", r"\bcoordinated (?:disclosure|release)\b",
)
_VENDOR_SIGNAL_RE = re.compile("|".join(_VENDOR_SIGNALS), re.IGNORECASE)

_AFFECTED_PHRASES = [
    # Allow dots inside version numbers (e.g. 2.3.1); terminate at sentence end.
    re.compile(r"(?:affects?|affected(?:\s+versions?)?)\s+([0-9][^.;]{2,80}?)(?:\s+and\s+(?:earlier|prior)|[.;]|$)", re.IGNORECASE),
    re.compile(r"(?:versions?)\s+([0-9][\w.\-]*)(?:\s+and\s+(?:earlier|prior))?", re.IGNORECASE),
]
_FIXED_PHRASES = [
    re.compile(r"(?:fixed|resolved|corrected)\s+in\s+(?:version\s+)?([0-9][\w.\-]*)", re.IGNORECASE),
    re.compile(r"(?:upgrade|update)\s+to\s+(?:version\s+)?([0-9][\w.\-]*)", re.IGNORECASE),
]
_PATCH_PHRASES = [
    re.compile(r"([^.]{0,60}(?:patch|fix|update|upgrade)[^.]{0,60}(?:available|released|provided)[^.]{0,40})", re.IGNORECASE),
]
_WORKAROUND_PHRASES = [
    re.compile(r"([^.]{0,60}workaround[^.]{0,80})", re.IGNORECASE),
    re.compile(r"([^.]{0,60}mitigat\w+[^.]{0,80})", re.IGNORECASE),
]
_EXPLOIT_PHRASES = [
    re.compile(r"([^.]{0,60}(?:actively exploit|exploited in the wild|proof.of.concept|PoC)[^.]{0,60})", re.IGNORECASE),
]


def _findall_spans(text: str, patterns: list[re.Pattern[str]], limit: int = 5) -> list[str]:
    spans: list[str] = []
    for pattern in patterns:
        for m in pattern.finditer(text):
            value = m.group(0).strip()
            if value and value not in spans:
                spans.append(value[:240])
            if len(spans) >= limit:
                return spans
    return spans


def extract_advisory_candidate(
    *,
    article_id: str,
    title: str,
    text: str,
    source_type: str | None = None,
) -> AdvisoryCandidate:
    """Extract a conservative advisory candidate from an article (§16, §17)."""
    combined = f"{title}\n{text}" if text else title

    cves = extract_cve_ids(combined)

    advisory_id = None
    for pattern in _ADVISORY_ID_RES:
        m = pattern.search(combined)
        if m:
            advisory_id = m.group(0)
            break

    vectors = _CVSS_VECTOR_RE.findall(combined)
    cwes = _CWE_RE.findall(combined)

    vendor_signal = bool(_VENDOR_SIGNAL_RE.search(combined))

    candidate = AdvisoryCandidate(
        suggested_advisory_id=advisory_id,
        cves=cves,
        affected_version_phrases=_findall_spans(combined, _AFFECTED_PHRASES),
        fixed_version_phrases=_findall_spans(combined, _FIXED_PHRASES),
        patch_available_phrases=_findall_spans(combined, _PATCH_PHRASES),
        workaround_phrases=_findall_spans(combined, _WORKAROUND_PHRASES),
        cvss_vectors=vectors,
        cwe_ids=[c.upper() for c in cwes],
        exploitation_phrases=_findall_spans(combined, _EXPLOIT_PHRASES),
    )

    # Decide whether this is a likely vendor/authority advisory (§16).
    # A CVE mention alone does NOT make it a vendor advisory.
    candidate.is_likely_vendor_advisory = vendor_signal and (
        advisory_id is not None or bool(candidate.cves)
    )

    # Confidence band (deterministic, documented).
    if candidate.is_likely_vendor_advisory and candidate.cves:
        candidate.confidence_band = ConfidenceBand.MEDIUM
    elif candidate.cves and (candidate.affected_version_phrases or candidate.fixed_version_phrases):
        candidate.confidence_band = ConfidenceBand.LOW
    else:
        candidate.confidence_band = ConfidenceBand.INSUFFICIENT

    candidate.review_state = (
        ReviewState.AUTO_ACCEPTED
        if candidate.confidence_band == ConfidenceBand.HIGH
        else ReviewState.PENDING_REVIEW
    )

    candidate.evidence_spans = _findall_spans(combined, [_VENDOR_SIGNAL_RE], limit=3)
    return candidate
