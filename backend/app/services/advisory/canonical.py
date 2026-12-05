"""Deterministic canonicalization and validation (Milestone 4 §7, §11, §12).

Pure functions with no I/O and no AI. Conservative: anything that cannot be
validated stays unknown/unresolved rather than being guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


# --- CVE canonicalization (§7) ---------------------------------------------
# CVE syntax: CVE-YYYY-NNNN+ (4-digit year, 4+ digit sequence).
_CVE_RE = re.compile(r"^CVE-(19|20)\d{2}-\d{4,7}$")
_CVE_EXTRACT_RE = re.compile(r"CVE[-\s]?(19|20)\d{2}[-\s]?\d{4,7}", re.IGNORECASE)


class CveValidationError(ValueError):
    """Raised when a CVE identifier fails canonical syntax validation."""


def canonicalize_cve(raw: str | None) -> str:
    """Return the canonical uppercase CVE form, or raise CveValidationError.

    Accepts common variants (lowercase, space/hyphen separators) and normalizes
    to strict `CVE-YYYY-NNNN` uppercase form.
    """
    if not raw or not raw.strip():
        raise CveValidationError("CVE identifier must not be empty.")
    candidate = raw.strip().upper().replace(" ", "-")
    candidate = re.sub(r"-+", "-", candidate)
    if not _CVE_RE.match(candidate):
        raise CveValidationError(f"Invalid CVE syntax: {raw!r}")
    return candidate


def extract_cve_ids(text: str) -> list[str]:
    """Extract canonical CVE IDs from free text, deduplicated, in order."""
    if not text:
        return []
    seen: list[str] = []
    for m in _CVE_EXTRACT_RE.finditer(text):
        try:
            cve = canonicalize_cve(m.group(0))
        except CveValidationError:
            continue
        if cve not in seen:
            seen.append(cve)
    return seen


def is_valid_cve(raw: str) -> bool:
    try:
        canonicalize_cve(raw)
        return True
    except CveValidationError:
        return False


# --- CVSS validation (§11) --------------------------------------------------
@dataclass(frozen=True)
class CvssValidation:
    valid: bool
    severity: str | None
    reason: str | None = None


_CVSS_SEVERITY_V3 = [
    (0.1, "low"),
    (4.0, "medium"),
    (7.0, "high"),
    (9.0, "critical"),
]
_CVSS_SEVERITY_V2 = [
    (0.1, "low"),
    (4.0, "medium"),
    (7.0, "high"),
]


def validate_cvss(version: str, score: float, vector: str | None) -> CvssValidation:
    """Conservatively validate a CVSS score/version/vector (§11).

    We validate ranges and coarse vector structure. We never recalculate the
    base score from the vector; the authoritative source value is preserved.
    """
    v = version.strip()
    if v not in ("2.0", "3.0", "3.1", "4.0"):
        return CvssValidation(False, None, f"Unsupported CVSS version: {version!r}")
    if not (0.0 <= score <= 10.0):
        return CvssValidation(False, None, f"Score {score} out of range [0,10]")

    if vector:
        expected_prefix = {
            "2.0": "AV:",
            "3.0": "CVSS:3.0/",
            "3.1": "CVSS:3.1/",
            "4.0": "CVSS:4.0/",
        }[v]
        if not vector.startswith(expected_prefix):
            return CvssValidation(
                False, None, f"Vector does not match CVSS {v} structure"
            )

    return CvssValidation(True, _severity_for(v, score))


def _severity_for(version: str, score: float) -> str | None:
    table = _CVSS_SEVERITY_V2 if version == "2.0" else _CVSS_SEVERITY_V3
    severity = None
    for threshold, label in table:
        if score >= threshold:
            severity = label
    # CVSS v3/v4: 0.0 is "none".
    if version != "2.0" and score == 0.0:
        severity = "none"
    return severity


# --- CPE validation (§12) ---------------------------------------------------
# CPE 2.3 formatted string: cpe:2.3:part:vendor:product:version:update:edition:
# language:sw_edition:target_sw:target_hw:other
_CPE_RE = re.compile(
    r"^cpe:2\.3:[aho]:[^:]*:[^:]*:[^:]*:[^:]*:[^:]*:[^:]*:[^:]*:[^:]*:[^:]*:[^:]*$"
)


def is_valid_cpe(cpe: str | None) -> bool:
    """Conservatively validate a CPE 2.3 formatted-string structure (§12)."""
    if not cpe:
        return False
    return bool(_CPE_RE.match(cpe.strip()))


# --- Version expression (§10, §17) -----------------------------------------
@dataclass(frozen=True)
class VersionExpression:
    """A preserved-verbatim version expression, optionally bounded.

    We never infer a semantic range the source did not state. `raw` is always
    the exact observed phrase; bounds are only populated when the phrase is an
    unambiguous simple comparison.
    """

    raw: str
    version_start: str | None = None
    version_end: str | None = None
    start_inclusive: bool | None = None
    end_inclusive: bool | None = None
    unresolved: bool = False


_SIMPLE_BOUNDS = [
    # (regex, start_or_end, inclusive)
    (re.compile(r"^(?:>=|greater than or equal to)\s*([0-9][\w.\-]*)$", re.IGNORECASE), "start", True),
    (re.compile(r"^(?:<=|less than or equal to)\s*([0-9][\w.\-]*)$", re.IGNORECASE), "end", True),
    (re.compile(r"^(?:>|greater than)\s*([0-9][\w.\-]*)$", re.IGNORECASE), "start", False),
    (re.compile(r"^(?:<|less than|prior to|before)\s*([0-9][\w.\-]*)$", re.IGNORECASE), "end", False),
    (re.compile(r"^(?:all versions? (?:prior|before) to|versions? before)\s*([0-9][\w.\-]*)$", re.IGNORECASE), "end", False),
]


def parse_version_expression(raw: str | None) -> VersionExpression:
    """Parse a version phrase conservatively (§17).

    Simple unambiguous comparisons (>=X, <X, "prior to X") are bounded; anything
    else is preserved as an unresolved candidate requiring review.
    """
    if not raw or not raw.strip():
        return VersionExpression(raw=raw or "", unresolved=True)
    text = raw.strip()
    for pattern, which, inclusive in _SIMPLE_BOUNDS:
        m = pattern.match(text)
        if m:
            version = m.group(1)
            if which == "start":
                return VersionExpression(raw=text, version_start=version, start_inclusive=inclusive)
            return VersionExpression(raw=text, version_end=version, end_inclusive=inclusive)
    return VersionExpression(raw=text, unresolved=True)
