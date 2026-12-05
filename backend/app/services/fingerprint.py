"""Canonical fingerprinting for duplicate prevention.

Database-level unique constraints are the primary dedup mechanism; these
fingerprints feed those constraints (PROMPT.md section 6).
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_url(url: str | None) -> str | None:
    """Normalize a URL for fingerprinting.

    Lowercases scheme/host, drops default ports, removes tracking query
    parameters and fragments, and sorts remaining query params.
    """
    if not url:
        return None

    url = url.strip()
    if not url:
        return None

    if "://" not in url:
        url = f"https://{url}"

    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    host = parsed.hostname or ""
    port = parsed.port

    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None

    netloc = host.lower()
    if port is not None:
        netloc = f"{netloc}:{port}"

    path = parsed.path.rstrip("/") or "/"

    # Drop common tracking parameters.
    tracking_params = {
        "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
        "utm_id", "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "referrer",
        "source", "cmpid", "s_id", "ns_mchannel", "ns_campaign",
    }
    query_pairs = [
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in tracking_params
    ]
    query = urlencode(sorted(query_pairs))

    normalized = urlunparse((scheme, netloc, path, "", query, ""))
    return normalized


def url_fingerprint(url: str | None) -> str | None:
    """Return the SHA-256 fingerprint of a normalized URL."""
    normalized = normalize_url(url)
    if normalized is None:
        return None
    return _sha256(normalized)


def content_fingerprint(content: str | None) -> str | None:
    """Return the SHA-256 fingerprint of normalized text content.

    Normalization collapses whitespace so minor formatting differences do not
    create spurious duplicates.
    """
    if not content:
        return None
    normalized = re.sub(r"\s+", " ", content.strip().lower())
    if not normalized:
        return None
    return _sha256(normalized)


def _canonical_component(value: str | None) -> str:
    if value is None:
        return "-"
    return re.sub(r"\s+", " ", value.strip().lower())


def research_fingerprint(
    *,
    research_type: str,
    topic: str,
    geographic_scope: str | None,
    date_range_start: datetime | None,
    date_range_end: datetime | None,
    language: str,
    source_scope: list[str] | None,
    research_depth: str,
) -> str:
    """Build the canonical research task fingerprint (PROMPT.md section 6.3)."""
    parts = [
        _canonical_component(research_type),
        _canonical_component(topic),
        _canonical_component(geographic_scope),
        date_range_start.strftime("%Y-%m-%d") if date_range_start else "-",
        date_range_end.strftime("%Y-%m-%d") if date_range_end else "-",
        _canonical_component(language),
        ",".join(sorted(_canonical_component(s) for s in (source_scope or []))),
        _canonical_component(research_depth),
    ]
    return _sha256("|".join(parts))


def report_generation_fingerprint(
    *,
    research_task_id: str | None,
    research_revision: int,
    report_type: str,
    language: str,
    template_id: str,
    template_version: int,
    document_revision: int,
) -> str:
    """Build the unique report generation identity (PROMPT.md section 6.4)."""
    parts = [
        _canonical_component(research_task_id),
        str(research_revision),
        _canonical_component(report_type),
        _canonical_component(language),
        _canonical_component(template_id),
        str(template_version),
        str(document_revision),
    ]
    return _sha256("|".join(parts))


def advisory_identity_fingerprint(
    *,
    cve_identifier: str | None,
    vendor: str,
    product: str,
    affected_version_scope: str | None,
    advisory_type: str,
    language: str,
) -> str:
    """Build the canonical advisory identity (PROMPT.md section 6.5)."""
    parts = [
        _canonical_component(cve_identifier),
        _canonical_component(vendor),
        _canonical_component(product),
        _canonical_component(affected_version_scope),
        _canonical_component(advisory_type),
        _canonical_component(language),
    ]
    return _sha256("|".join(parts))


def report_generation_identity(
    *,
    research_task_id: str | None,
    research_revision_id: str | None,
    report_type: str,
    language: str,
    template_id: str,
    template_version: int,
    renderer_version: str,
    document_revision: int,
    config_snapshot: dict | None,
    regeneration_counter: int = 0,
) -> str:
    """Deterministic generation identity for a report document revision (§10).

    Distinct from the legacy ``report_generation_fingerprint`` (which lacks the
    renderer version and research revision). A changed template version, research
    revision, renderer version, config snapshot, or explicit regeneration counter
    produces a new identity — and therefore a new document revision.
    """
    import json

    config_component = json.dumps(
        config_snapshot or {}, sort_keys=True, separators=(",", ":"), default=str,
    )
    parts = [
        _canonical_component(research_task_id),
        _canonical_component(research_revision_id),
        _canonical_component(report_type),
        _canonical_component(language),
        _canonical_component(template_id),
        str(template_version),
        _canonical_component(renderer_version),
        str(document_revision),
        config_component,
        str(regeneration_counter),
    ]
    return _sha256("|".join(parts))
