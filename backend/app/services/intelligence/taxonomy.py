"""Centralized, versioned intelligence taxonomy (Milestone 3 §8, §10).

Single source of truth for categories, confidence bands, and thresholds so no
taxonomy decision is hardcoded across unrelated service files. Deterministic
rule scores are NOT statistical probabilities; bands are documented thresholds.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.models.enums import ConfidenceBand, IntelligenceCategory

# Pipeline / taxonomy / rule versions. Bump these to force reprocessing with a
# new processing revision (§19).
TAXONOMY_VERSION = 1
CLASSIFICATION_RULE_SET_VERSION = 1
EXTRACTION_RULE_SET_VERSION = 1
PIPELINE_VERSION = 1

# All taxonomy categories (multi-label). UNCLASSIFIED is the explicit empty state.
ALL_CATEGORIES: tuple[IntelligenceCategory, ...] = tuple(
    c for c in IntelligenceCategory if c != IntelligenceCategory.UNCLASSIFIED
)
PRIMARY_ELIGIBLE: frozenset[IntelligenceCategory] = frozenset(ALL_CATEGORIES)

VALID_CATEGORY_VALUES: frozenset[str] = frozenset(c.value for c in IntelligenceCategory)


@dataclass(frozen=True)
class ConfidenceThresholds:
    """Versioned, configurable rule-score thresholds (§10)."""

    high: float = 3.0
    medium: float = 1.5
    low: float = 0.5

    def band_for(self, score: float) -> ConfidenceBand:
        """Map a deterministic rule score to a confidence band.

        The score is a weighted sum of rule evidence; it is a rule score, not a
        calibrated probability.
        """
        if score >= self.high:
            return ConfidenceBand.HIGH
        if score >= self.medium:
            return ConfidenceBand.MEDIUM
        if score >= self.low:
            return ConfidenceBand.LOW
        return ConfidenceBand.INSUFFICIENT


CONFIDENCE_THRESHOLDS = ConfidenceThresholds()


def validate_category(value: str) -> IntelligenceCategory:
    """Validate and normalize a category string, raising ValueError if invalid."""
    try:
        return IntelligenceCategory(value)
    except ValueError as exc:
        raise ValueError(f"Unknown intelligence category: {value!r}") from exc


def validate_categories(values: list[str]) -> list[IntelligenceCategory]:
    """Validate a list of category strings (multi-label), deduplicated."""
    seen: list[IntelligenceCategory] = []
    for v in values:
        cat = validate_category(v)
        if cat not in seen:
            seen.append(cat)
    return seen


def band_label(band: ConfidenceBand) -> str:
    """Human-readable confidence band description for docs/API."""
    return {
        ConfidenceBand.HIGH: "High rule-score confidence (auto-acceptable machine label)",
        ConfidenceBand.MEDIUM: "Medium rule-score confidence (enters review)",
        ConfidenceBand.LOW: "Low rule-score confidence (candidate only)",
        ConfidenceBand.INSUFFICIENT: "Insufficient evidence (unclassified)",
    }[band]
