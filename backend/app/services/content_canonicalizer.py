"""Content canonicalization for duplicate detection (Milestone 2 §10).

Converts extracted article text into a canonical form for content_fingerprint.
Preserves technically meaningful tokens (CVEs, IPs, hashes, dates, versions)
while collapsing formatting differences that do not change meaning.
"""

from __future__ import annotations

import html
import re
import unicodedata

# Unicode normalization applied before comparison.
_WHITESPACE_RE = re.compile(r"\s+")
_CONTROL_RE = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f]")


def canonicalize_content(text: str | None) -> str:
    """Return canonicalized text for fingerprinting.

    Steps: HTML unescape, Unicode NFC normalization, control-char removal,
    whitespace collapse. Meaningful tokens (CVE-YYYY-NNNN, IPs, hashes, dates,
    versions) are preserved because only whitespace/casing-agnostic whitespace
    handling is applied; case is preserved to avoid changing meaning.
    """
    if not text:
        return ""

    # Unescape HTML entities (&amp; -> &, &#39; -> ') safely.
    value = html.unescape(text)

    # Normalize Unicode to NFC (composed form) for consistent comparison.
    value = unicodedata.normalize("NFC", value)

    # Remove control characters except tab/newline (handled next).
    value = _CONTROL_RE.sub(" ", value)

    # Collapse all whitespace (including newlines/tabs) to single spaces.
    value = _WHITESPACE_RE.sub(" ", value)

    return value.strip()


def word_count(text: str | None) -> int:
    """Return the number of words in text (after canonicalization)."""
    canonical = canonicalize_content(text)
    if not canonical:
        return 0
    return len(canonical.split(" "))
