"""CVE / CVSS / CWE / CPE / version-expr identifier tests (§29.1, §29.5, §12)."""

from __future__ import annotations

import pytest

from app.services.advisory.canonical import (
    CveValidationError,
    canonicalize_cve,
    extract_cve_ids,
    is_valid_cpe,
    parse_version_expression,
    validate_cvss,
)


def test_valid_cve_normalization_uppercase():
    assert canonicalize_cve("cve-2024-1234") == "CVE-2024-1234"
    assert canonicalize_cve("CVE  2021-34567") == "CVE-2021-34567"


@pytest.mark.parametrize("bad", ["CVE-24-12", "CVE-2024-12", "not-a-cve", "", "CVE-XXXX-0000"])
def test_invalid_cve_syntax_rejected(bad):
    with pytest.raises(CveValidationError):
        canonicalize_cve(bad)


def test_duplicate_cve_prevented_in_extraction():
    assert extract_cve_ids("CVE-2024-1234 and cve-2024-1234 again") == ["CVE-2024-1234"]


def test_extract_cve_ids_from_text():
    assert extract_cve_ids("affects CVE-2024-1 and CVE-2023-99999") == ["CVE-2023-99999"]


def test_cvss_valid_ranges_and_severity():
    assert validate_cvss("3.1", 9.8, "CVSS:3.1/AV:N/AC:L/PR:N/UI:N").valid
    assert validate_cvss("3.1", 9.8, None).severity == "critical"
    assert validate_cvss("2.0", 7.5, "AV:N/AC:L/Au:N/C:C/I:C/A:C").severity == "high"


@pytest.mark.parametrize("version,score,vector", [
    ("3.1", 11.0, None),
    ("3.1", -1.0, None),
    ("5.0", 5.0, None),
    ("3.1", 5.0, "AV:N/AC:L/PR:N/UI:N"),  # wrong prefix
])
def test_cvss_invalid_rejected(version, score, vector):
    assert not validate_cvss(version, score, vector).valid


def test_cpe_preserved_and_validated():
    good = "cpe:2.3:a:acme:widget:*:*:*:*:*:*:*:*"
    assert is_valid_cpe(good)
    assert not is_valid_cpe("cpe:2.3:a:acme:widget")
    assert not is_valid_cpe("not a cpe")


def test_version_expression_preserves_raw():
    expr = parse_version_expression("All versions prior to 2.3.1")
    assert expr.raw == "All versions prior to 2.3.1"
    assert expr.version_end == "2.3.1"
    assert expr.end_inclusive is False


def test_version_expression_unresolved():
    expr = parse_version_expression("some unparseable phrase")
    assert expr.unresolved is True
    assert expr.version_start is None and expr.version_end is None
