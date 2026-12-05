"""Structured extraction tests (Milestone 3 §27.2)."""

from __future__ import annotations

from app.services.intelligence.extraction import (
    extract_attack_ids,
    extract_cves,
    extract_indicators,
)


def test_cve_normalization_uppercase():
    out = extract_cves("cve-2024-1234 advisory", "")
    assert out[0].value == "CVE-2024-1234"


def test_cve_invalid_like_text_not_matched():
    out = extract_cves("CVE-24-12 and CVE-XXXX-0000", "")
    assert out == []


def test_cve_format_observed_not_nvd():
    out = extract_cves("CVE-2024-1234", "")
    assert out[0].extra["validity"] == "format_observed"


def test_attack_technique_and_subtechnique():
    out = extract_attack_ids("", "Uses T1059 and T1059.001")
    values = {a.value for a in out}
    assert "T1059" in values and "T1059.001" in values


def test_attack_no_name_assigned():
    out = extract_attack_ids("", "T1059")
    assert out[0].extra["name_assigned"] is False


def test_ipv4_extraction():
    out = extract_indicators("", "C2 at 185.220.101.5 observed")
    assert any(i.kind == "ipv4" and i.normalized == "185.220.101.5" for i in out)


def test_private_ipv4_excluded():
    out = extract_indicators("", "internal 10.0.0.1 and 192.168.1.1")
    assert not any(i.kind == "ipv4" for i in out)


def test_defanged_domain():
    out = extract_indicators("", "C2 evil-c2[.]com observed")
    domains = [i for i in out if i.kind == "domain"]
    assert any(i.normalized == "evil-c2.com" for i in domains)


def test_benign_url_filtered():
    out = extract_indicators("", "See https://www.cisa.gov/news and https://analytics.google.com/x")
    assert not any(i.kind == "url" for i in out)


def test_hashes():
    md5 = "44d88612fea8a8f36de82e127127abb8"
    sha256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    out = extract_indicators("", f"hashes {md5} {sha256}")
    kinds = {i.kind for i in out}
    assert "md5" in kinds and "sha256" in kinds


def test_unicode_text_extraction():
    out = extract_cves("Analisis kerentanan CVE-2024-5678", "")
    assert out[0].value == "CVE-2024-5678"


def test_duplicate_occurrence_counted():
    out = extract_cves("CVE-2024-1234 and CVE-2024-1234 again", "more CVE-2024-1234")
    assert out[0].occurrence_count == 3
