"""Conservative relationship observation extraction (Milestone 3 §17).

Relationships are created ONLY when explicit conservative patterns support them.
Attribution is treated as especially sensitive: "suspected", "reportedly",
""possibly", "alleged", "denied" qualifiers are preserved and NEVER converted to
confirmed attribution. No graph database; observations only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.enums import ConfidenceBand, RelationshipType, ReviewState


@dataclass
class RelationshipCandidate:
    """A conservative relationship candidate (§17)."""

    subject_text: str
    predicate: str
    object_text: str
    qualifier: str | None
    evidence_span: str
    confidence_band: str
    review_state: str


# Each pattern captures (subject, object) with an explicit predicate verb.
# Bounded, literal-ish patterns; no open-ended NER.
_REL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (RelationshipType.USES, re.compile(
        r"(?P<subj>[A-Z][A-Za-z0-9.\-_ ]{2,40}?)\s+(?:is known to use|uses|utilizes|leverag(?:es|ed))\s+"
        r"(?P<obj>[A-Z][A-Za-z0-9.\-_ ]{2,40}?)(?:\s+malware|\s+tool|\s+ransomware|\s+to\b|[.,;])", re.IGNORECASE)),
    (RelationshipType.TARGETS, re.compile(
        r"(?P<subj>[A-Z][A-Za-z0-9.\-_ ]{2,40}?)\s+(?:targets|targeted|targeting)\s+"
        r"(?P<obj>[A-Z][A-Za-z0-9.\-_ ]{2,40}?)(?:\s+(?:organizations|companies|sector|industry|entities)|[.,;])", re.IGNORECASE)),
    (RelationshipType.EXPLOITS, re.compile(
        r"(?P<subj>[A-Z][A-Za-z0-9.\-_ ]{2,40}?)\s+(?:exploits|exploited|exploiting)\s+"
        r"(?P<obj>CVE-\d{4}-\d{4,7})", re.IGNORECASE)),
    (RelationshipType.DELIVERS, re.compile(
        r"(?P<subj>[A-Z][A-Za-z0-9.\-_ ]{2,40}?)\s+(?:delivers|delivered|distributes|dropping)\s+"
        r"(?P<obj>[A-Z][A-Za-z0-9.\-_ ]{2,40}?)(?:\s+(?:ransomware|malware|payload|loader)|[.,;])", re.IGNORECASE)),
]

# Attribution qualifier detection: preserve, never escalate (§17).
_HEDGE_TERMS = ("suspected", "reportedly", "possibly", "alleged", "allegedly",
                "believed to be", "thought to be", "may be", "could be")
_DENIED_TERMS = ("denied", "refuted", "disputed")
_CONFIRMED_TERMS = ("confirmed", "confirmed that", "attributed")


def _detect_qualifier(sentence: str) -> str | None:
    low = sentence.lower()
    if any(t in low for t in _DENIED_TERMS):
        return "denied"
    if any(t in low for t in _HEDGE_TERMS):
        return "reported"
    if any(t in low for t in _CONFIRMED_TERMS):
        return "confirmed"
    return None


def extract_relationships(
    text: str,
    known_entity_names: set[str],
) -> list[RelationshipCandidate]:
    """Extract conservative relationship candidates from article text (§17).

    known_entity_names: normalized names of entities already resolved in this
    article (subject/object must reference a known entity to avoid fabricating).
    Attribution involving hedges stays 'reported' + PENDING_REVIEW.
    """
    if not text:
        return []

    lowered_names = {n.lower() for n in known_entity_names}
    candidates: list[RelationshipCandidate] = []
    seen: set[tuple[str, str, str]] = set()

    for predicate, pattern in _REL_PATTERNS:
        for m in pattern.finditer(text):
            subj = m.group("subj").strip()
            obj = m.group("obj").strip()
            subj_low, obj_low = subj.lower(), obj.lower()

            # Subject and object must reference known entities (conservative).
            subj_known = any(s in subj_low or subj_low in s for s in lowered_names)
            obj_known = any(o in obj_low or obj_low in o for o in lowered_names)
            if not (subj_known and obj_known):
                continue

            start = max(0, m.start() - 40)
            end = min(len(text), m.end() + 40)
            sentence = text[start:end].replace("\n", " ").strip()[:240]
            qualifier = _detect_qualifier(sentence)

            key = (subj_low, predicate, obj_low)
            if key in seen:
                continue
            seen.add(key)

            if predicate == RelationshipType.ATTRIBUTED_TO:
                band = ConfidenceBand.LOW
                state = ReviewState.PENDING_REVIEW
            elif qualifier in ("reported", "denied"):
                band = ConfidenceBand.LOW
                state = ReviewState.PENDING_REVIEW
            else:
                band = ConfidenceBand.MEDIUM
                state = ReviewState.PENDING_REVIEW

            candidates.append(RelationshipCandidate(
                subject_text=subj, predicate=predicate, object_text=obj,
                qualifier=qualifier, evidence_span=sentence,
                confidence_band=band, review_state=state,
            ))

    return candidates
