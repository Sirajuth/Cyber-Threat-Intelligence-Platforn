"""Classification engine tests (Milestone 3 §27.1)."""

from __future__ import annotations

import pytest

from app.models.enums import ConfidenceBand
from app.services.intelligence.classification_engine import (
    ArticleInput,
    RuleDefinitionError,
    classify_article,
    compile_rule,
    review_state_for_band,
)
from app.services.intelligence.taxonomy import CONFIDENCE_THRESHOLDS


def _rules():
    return [
        compile_rule("R_RW", "ransomware", {
            "positive": [{"id": "rw", "terms": [r"ransomware"], "field": "any"}],
            "required_any": [["encrypt", "ransom"]], "min_matches": 1,
        }, weight=2.0),
        compile_rule("R_VULN", "vulnerability", {
            "positive": [{"id": "cve", "terms": [r"CVE-\d{4}-\d{4,7}"], "field": "any"}],
            "min_matches": 1,
        }, weight=2.0),
        compile_rule("R_CAMP", "cyber_campaign", {
            "positive": [{"id": "camp", "terms": [r"campaign"], "field": "any"}],
            "required_any": [["phishing", "targeted", "attacks against"]], "min_matches": 1,
        }, weight=1.0),
    ]


def test_multi_label_classification():
    a = ArticleInput("1", "Ransomware CVE-2024-1234 details", "ransomware encrypt with CVE-2024-1234")
    out = classify_article(a, _rules())
    cats = {r["category"] for r in out.results}
    assert "ransomware" in cats and "vulnerability" in cats


def test_primary_category_selection():
    a = ArticleInput("1", "CVE-2024-1234", "CVE-2024-1234 disclosed")
    out = classify_article(a, _rules())
    assert out.primary_category == "vulnerability"
    primaries = [r for r in out.results if r["is_primary"]]
    assert len(primaries) == 1


def test_single_keyword_campaign_does_not_classify():
    a = ArticleInput("1", "Marketing campaign", "A marketing campaign launched")
    out = classify_article(a, _rules())
    assert out.primary_category is None
    assert all(r["category"] != "cyber_campaign" for r in out.results)


def test_negative_rule_vetoes():
    rules = [compile_rule("R_MW", "malware", {
        "positive": [{"id": "v", "terms": [r"\bvirus\b"], "field": "any"}],
        "negative": ["virus scan"], "min_matches": 1,
    })]
    a = ArticleInput("1", "Free virus scan", "Run a virus scan today")
    out = classify_article(a, rules)
    assert all(r["category"] != "malware" for r in out.results)


def test_insufficient_evidence_is_unclassified():
    rules = [compile_rule("R_RW", "ransomware", {
        "positive": [{"id": "rw", "terms": [r"ransomware"], "field": "any"}],
        "required_any": [["encrypt"]], "min_matches": 1,
    }, weight=0.1)]
    a = ArticleInput("1", "Ransomware mentioned briefly", "ransomware")
    out = classify_article(a, rules)
    assert out.primary_category is None


def test_score_bands_are_rule_scores_not_probabilities():
    # Documented: score is a rule score, band thresholds versioned.
    assert CONFIDENCE_THRESHOLDS.high > CONFIDENCE_THRESHOLDS.medium > CONFIDENCE_THRESHOLDS.low
    assert CONFIDENCE_THRESHOLDS.band_for(10.0) == ConfidenceBand.HIGH
    assert CONFIDENCE_THRESHOLDS.band_for(2.0) == ConfidenceBand.MEDIUM
    assert CONFIDENCE_THRESHOLDS.band_for(0.6) == ConfidenceBand.LOW
    assert CONFIDENCE_THRESHOLDS.band_for(0.1) == ConfidenceBand.INSUFFICIENT


def test_review_state_for_band():
    assert review_state_for_band(ConfidenceBand.HIGH) == "auto_accepted"
    assert review_state_for_band(ConfidenceBand.MEDIUM) == "pending_review"
    assert review_state_for_band(ConfidenceBand.LOW) == "pending_review"


def test_rule_version_change_recompiles():
    # Same article, stronger rule -> higher band.
    a = ArticleInput("1", "ransomware encrypt", "ransomware encrypt files")
    weak = [compile_rule("R", "ransomware", {"positive": [{"id": "x", "terms": [r"ransomware"], "field": "any"}], "min_matches": 1}, weight=0.2)]
    strong = [compile_rule("R", "ransomware", {"positive": [{"id": "x", "terms": [r"ransomware"], "field": "any"}], "min_matches": 1}, weight=5.0)]
    assert classify_article(a, strong).primary_category == "ransomware"
    assert classify_article(a, weak).primary_category is None


def test_invalid_pattern_raises():
    with pytest.raises(RuleDefinitionError):
        compile_rule("R", "malware", {"positive": [{"id": "x", "terms": ["(" * 50], "field": "any"}]})


def test_indonesian_rule():
    rules = [compile_rule("ID_RW", "ransomware", {
        "positive": [{"id": "rw", "terms": [r"ransomware"], "field": "any"}],
        "required_any": [["terenkripsi", "tebusan"]], "min_matches": 1,
    }, weight=2.0)]
    a = ArticleInput("1", "Serangan ransomware", "Data korban terenkripsi dan diminta tebusan")
    out = classify_article(a, rules)
    assert out.primary_category == "ransomware"
