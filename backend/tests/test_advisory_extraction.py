"""Deterministic advisory extraction tests (§27.4 advisory subset, §17)."""

from __future__ import annotations

from app.services.advisory.extraction import extract_advisory_candidate


def test_vendor_advisory_detected():
    c = extract_advisory_candidate(
        article_id="a", title="Vendor Security Advisory SA25-001",
        text="Vendor released advisory for ProductX. Fixed in 2.3.2. CVE-2024-12345.",
    )
    assert c.is_likely_vendor_advisory is True
    assert "CVE-2024-12345" in c.cves


def test_cve_mention_alone_is_not_vendor_advisory():
    c = extract_advisory_candidate(
        article_id="a", title="News about CVE-2024-9999",
        text="Researchers discussed CVE-2024-9999 at a conference.",
    )
    assert c.is_likely_vendor_advisory is False
    assert c.confidence_band == "insufficient"


def test_fixed_version_extraction_preserves_full_version():
    c = extract_advisory_candidate(
        article_id="a", title="Advisory",
        text="Fixed in 2.3.2. Upgrade to version 3.0.1.",
    )
    assert "2.3.2" in " ".join(c.fixed_version_phrases)
    assert "3.0.1" in " ".join(c.fixed_version_phrases)


def test_cvss_vector_and_cwe_extracted():
    c = extract_advisory_candidate(
        article_id="a", title="Advisory",
        text="CVSS:3.1/AV:N/AC:L/PR:N/UI:N. CWE-79 referenced.",
    )
    assert "CVSS:3.1/AV:N/AC:L/PR:N/UI:N" in c.cvss_vectors
    assert "CWE-79" in c.cwe_ids
