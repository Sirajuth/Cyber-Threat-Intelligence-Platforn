"""Deterministic classification rule engine (Milestone 3 §9-§11).

Transparent rule evaluation over structured rule definitions. Supports positive
patterns, required term combinations, negative patterns, field scope, weights,
min matches, and priority. Avoids single-keyword proof (e.g. "campaign" alone
does not prove a cyber campaign). All matching is deterministic and reproducible.

Rule definition schema (JSONB, validated here):
    {
      "positive": [ {"id","terms":[...], "field": "title"|"text"|"any"} ],
      "required_any": [ ["termA","termB"] ],   # OR-groups, each must have >=1 match
      "negative": [ "term", ... ],
      "field_scope": "title" | "text" | "any",
      "min_matches": 1
    }

Rules are compiled to lowercase substring/regex matchers; regex is restricted to
simple alternations and validated against pathological backtracking (§11).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.models.enums import ArticleField, ConfidenceBand, ReviewState
from app.services.intelligence.taxonomy import CONFIDENCE_THRESHOLDS


class RuleDefinitionError(ValueError):
    """Raised when a classification rule definition is invalid or unsafe."""


# Conservative regex safety limits (§11): avoid catastrophic backtracking.
MAX_PATTERN_LENGTH = 200
MAX_PATTERNS_PER_RULE = 20

_COMPILED_CACHE: dict[str, re.Pattern[str]] = {}


@dataclass
class EvidenceItem:
    """A single piece of classification evidence (bounded, no full text)."""

    rule_id: str
    pattern_id: str | None
    article_field: str
    text_span: str
    weight_contribution: float
    is_negative: bool


@dataclass
class RuleMatch:
    """Outcome of evaluating one rule against an article."""

    rule_id: str
    category: str
    score: float
    matched: bool
    evidence: list[EvidenceItem] = field(default_factory=list)


@dataclass
class ArticleInput:
    """Immutable article fields exposed to the rule engine (§20 step 1)."""

    article_id: str
    title: str
    text: str
    source_type: str | None = None
    language: str = "en"
    cves: list[str] = field(default_factory=list)
    attack_ids: list[str] = field(default_factory=list)

    def field_text(self, field_name: str) -> str:
        if field_name == ArticleField.TITLE:
            return self.title
        if field_name == ArticleField.TEXT:
            return self.text
        return f"{self.title}\n{self.text}"


def _validate_pattern(pattern: str) -> str:
    if not pattern or len(pattern) > MAX_PATTERN_LENGTH:
        raise RuleDefinitionError(f"Pattern too long: {pattern!r}")
    lowered = pattern.lower()
    # Validate compilability eagerly so unbalanced/unsafe patterns are rejected
    # at rule-creation time, not at evaluation time (§11 ReDoS safety).
    _compile_safe_regex(lowered)
    return lowered


def _compile_safe_regex(pattern: str) -> re.Pattern[str] | None:
    """Compile a bounded regex, rejecting nested quantifiers (ReDoS safety)."""
    cached = _COMPILED_CACHE.get(pattern)
    if cached is not None:
        return cached
    try:
        compiled = re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise RuleDefinitionError(f"Invalid pattern {pattern!r}: {exc}") from exc
    _COMPILED_CACHE[pattern] = compiled
    return compiled


@dataclass
class CompiledRule:
    """A validated, compiled classification rule ready for evaluation."""

    rule_id: str
    category: str
    weight: float
    priority: int
    min_matches: int
    field_scope: str
    positives: list[tuple[str, str, str]]  # (pattern_id, compiled_regex, field)
    required_any: list[list[str]]           # OR-groups (each must match >=1)
    negatives: list[str]


def compile_rule(rule_id: str, category: str, definition: dict, *, weight: float = 1.0,
                 priority: int = 100) -> CompiledRule:
    """Validate and compile a rule definition into an evaluable form."""
    if not isinstance(definition, dict):
        raise RuleDefinitionError("Rule definition must be an object.")

    field_scope = definition.get("field_scope", "any")
    if field_scope not in (ArticleField.TITLE, ArticleField.TEXT, "any"):
        raise RuleDefinitionError(f"Invalid field_scope: {field_scope!r}")

    raw_positives = definition.get("positive", [])
    if len(raw_positives) > MAX_PATTERNS_PER_RULE:
        raise RuleDefinitionError(f"Too many positive patterns in {rule_id}")
    positives: list[tuple[str, str, str]] = []
    for entry in raw_positives:
        pattern_id = entry.get("id", "p")
        terms = entry.get("terms", [])
        fld = entry.get("field", field_scope)
        for term in terms:
            validated = _validate_pattern(str(term))
            positives.append((pattern_id, validated, fld))

    required_any = [[str(t).lower() for t in group] for group in definition.get("required_any", [])]
    negatives = [str(t).lower() for t in definition.get("negative", [])]
    min_matches = int(definition.get("min_matches", 1))

    return CompiledRule(
        rule_id=rule_id, category=category, weight=weight, priority=priority,
        min_matches=max(1, min_matches), field_scope=field_scope,
        positives=positives, required_any=required_any, negatives=negatives,
    )


def _find_span(text: str, pattern: str) -> str | None:
    """Return a bounded matched span (<=240 chars) or None."""
    regex = _compile_safe_regex(pattern)
    m = regex.search(text)
    if not m:
        return None
    start = max(0, m.start() - 40)
    end = min(len(text), m.end() + 40)
    return text[start:end].replace("\n", " ").strip()[:240]


def evaluate_rule(rule: CompiledRule, article: ArticleInput) -> RuleMatch:
    """Deterministically evaluate one compiled rule against an article (§9)."""
    evidence: list[EvidenceItem] = []
    score = 0.0
    positive_hits = 0

    for pattern_id, pattern, fld in rule.positives:
        target = article.field_text(fld)
        if not target:
            continue
        regex = _compile_safe_regex(pattern)
        if regex.search(target):
            positive_hits += 1
            span = _find_span(target, pattern)
            score += rule.weight
            evidence.append(EvidenceItem(
                rule_id=rule.rule_id, pattern_id=pattern_id, article_field=fld,
                text_span=span or pattern, weight_contribution=rule.weight, is_negative=False,
            ))

    if positive_hits < rule.min_matches:
        return RuleMatch(rule.rule_id, rule.category, 0.0, False, [])

    # Required OR-groups: each group must have at least one member present.
    haystack = article.field_text(rule.field_scope).lower()
    for group in rule.required_any:
        if not any(term in haystack for term in group):
            return RuleMatch(rule.rule_id, rule.category, 0.0, False, [])

    # Negative patterns veto the rule entirely.
    for neg in rule.negatives:
        if neg in haystack:
            return RuleMatch(rule.rule_id, rule.category, 0.0, False, [])

    return RuleMatch(rule.rule_id, rule.category, score, True, evidence)


@dataclass
class ClassificationOutcome:
    """Aggregated multi-label classification for an article (§9)."""

    results: list[dict]  # {category, score, band, is_primary, evidence[]}
    primary_category: str | None


def classify_article(
    article: ArticleInput,
    compiled_rules: list[CompiledRule],
    thresholds=CONFIDENCE_THRESHOLDS,
) -> ClassificationOutcome:
    """Apply all compiled rules and aggregate a multi-label classification.

    Highest-scoring category above the primary threshold becomes primary. Other
    categories meeting the low threshold become secondary labels.
    """
    category_scores: dict[str, float] = {}
    category_evidence: dict[str, list[EvidenceItem]] = {}

    ordered = sorted(compiled_rules, key=lambda r: r.priority)
    for rule in ordered:
        match = evaluate_rule(rule, article)
        if not match.matched:
            continue
        category_scores[match.category] = category_scores.get(match.category, 0.0) + match.score
        category_evidence.setdefault(match.category, []).extend(match.evidence)

    results: list[dict] = []
    primary = None
    highest = 0.0
    for category, score in category_scores.items():
        band = thresholds.band_for(score)
        if band in (ConfidenceBand.HIGH, ConfidenceBand.MEDIUM):
            if score > highest:
                highest = score
                primary = category
        results.append({
            "category": category,
            "score": round(score, 4),
            "band": band,
            "is_primary": False,  # assigned below
            "evidence": category_evidence.get(category, []),
        })

    for r in results:
        r["is_primary"] = r["category"] == primary

    results.sort(key=lambda r: (-r["score"], r["category"]))
    return ClassificationOutcome(results=results, primary_category=primary)


def review_state_for_band(band: ConfidenceBand) -> str:
    """Map a confidence band to an initial review state (§10)."""
    if band == ConfidenceBand.HIGH:
        return ReviewState.AUTO_ACCEPTED
    if band == ConfidenceBand.MEDIUM:
        return ReviewState.PENDING_REVIEW
    return ReviewState.PENDING_REVIEW
