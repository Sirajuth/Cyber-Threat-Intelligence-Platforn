"""Deterministic structured extraction (Milestone 3 §14).

High-confidence format extraction: CVE IDs, MITRE ATT&CK technique IDs, and
conservative indicator candidates (IP, domain, URL, email, hashes) with defang
recognition. All extraction is regex/format-based; no AI. CVE syntax match does
NOT claim NVD validity; it is "format-observed".

Indicator context filtering avoids treating publisher/navigation/analytics URLs,
CSS/image assets, and author emails as malicious indicators by default (§14.3).
Never visits or resolves extracted indicators.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from app.models.enums import ArticleField, ConfidenceBand, IndicatorType


@dataclass
class ExtractedItem:
    """A single extracted structured value with bounded evidence (§14)."""

    value: str          # canonical/uppercase form
    normalized: str
    kind: str           # IndicatorType / 'cve' / 'attack_technique'
    article_field: str
    text_span: str
    occurrence_count: int
    confidence_band: ConfidenceBand
    defanged_form: str | None = None
    appeared_defanged: bool = False
    extra: dict | None = None


# --- CVE (§14.1) ------------------------------------------------------------
_CVE_RE = re.compile(r"\bCVE[-\s]?(19|20)\d{2}[-\s]?\d{4,7}\b", re.IGNORECASE)


def extract_cves(title: str, text: str) -> list[ExtractedItem]:
    """Extract CVE IDs (case-insensitive, canonical uppercase, deduplicated)."""
    counts: dict[str, list[tuple[str, str]]] = {}
    for fld_name, content in ((ArticleField.TITLE, title), (ArticleField.TEXT, text)):
        if not content:
            continue
        for m in _CVE_RE.finditer(content):
            canonical = "CVE-" + m.group(0)[3:].replace(" ", "-").upper().replace("CVE--", "CVE-")
            canonical = re.sub(r"[-\s]+", "-", m.group(0).upper())
            counts.setdefault(canonical, []).append((fld_name, content))

    results: list[ExtractedItem] = []
    for canonical, occurrences in counts.items():
        fld_name, content = occurrences[0]
        m = _CVE_RE.search(content)
        span = content[max(0, m.start() - 30): m.end() + 30].replace("\n", " ").strip()[:240] if m else canonical
        results.append(ExtractedItem(
            value=canonical, normalized=canonical, kind="cve", article_field=fld_name,
            text_span=span, occurrence_count=len(occurrences),
            confidence_band=ConfidenceBand.HIGH,
            extra={"validity": "format_observed"},  # NOT NVD-validated
        ))
    return results


# --- MITRE ATT&CK (§14.2) ---------------------------------------------------
_ATTACK_RE = re.compile(r"\bT\d{4}(?:\.\d{3})?\b")


def extract_attack_ids(title: str, text: str) -> list[ExtractedItem]:
    """Extract ATT&CK technique/sub-technique IDs (canonical uppercase)."""
    counts: dict[str, list[str]] = {}
    for fld_name, content in ((ArticleField.TITLE, title), (ArticleField.TEXT, text)):
        if not content:
            continue
        for m in _ATTACK_RE.finditer(content):
            counts.setdefault(m.group(0).upper(), []).append(fld_name)

    results: list[ExtractedItem] = []
    for canonical, fields in counts.items():
        fld_name = fields[0]
        results.append(ExtractedItem(
            value=canonical, normalized=canonical, kind="attack_technique",
            article_field=fld_name, text_span=canonical,
            occurrence_count=len(fields), confidence_band=ConfidenceBand.HIGH,
            extra={"name_assigned": False},  # no name unless versioned ATT&CK dataset added
        ))
    return results


# --- Indicators (§14.3) -----------------------------------------------------
# Defanging: hxxp, hxxps, [.] , [@]
_DEFANG_HTTP = re.compile(r"\bhxxps?\b", re.IGNORECASE)
_DEFANG_DOT = re.compile(r"\[\.\]")
_DEFANG_AT = re.compile(r"\[@\]")

# Pre-compiled defang → plain transforms for normalized matching.
_TO_HTTP = re.compile(r"\bhxxps?\b", re.IGNORECASE)


def _unfold_defanged(text: str) -> tuple[str, bool]:
    """Unfold common defanging for normalized matching; report if defanged.

    Does NOT alter the original observed text (preserved separately).
    """
    was_defanged = bool(_DEFANG_HTTP.search(text) or _DEFANG_DOT.search(text) or _DEFANG_AT.search(text))
    if not was_defanged:
        return text, False
    out = _TO_HTTP.sub("http", text)
    out = _DEFANG_DOT.sub(".", out)
    out = _DEFANG_AT.sub("@", out)
    return out, was_defanged

_MD5_RE = re.compile(r"\b[a-f0-9]{32}\b", re.IGNORECASE)
_SHA1_RE = re.compile(r"\b[a-f0-9]{40}\b", re.IGNORECASE)
_SHA256_RE = re.compile(r"\b[a-f0-9]{64}\b", re.IGNORECASE)
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_URL_RE = re.compile(r"\b(?:https?://|hxxps?://|www\.)[^\s\"'<>)]+", re.IGNORECASE)

# Hostname labels for domain extraction (excluding pure-IP and file extensions).
_TLD_RE = re.compile(
    r"\b(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)"
    r"(?:com|net|org|io|gov|edu|mil|info|biz|ru|cn|de|uk|nl|se|fr|it|es|br|in|jp|xyz|top|online|site|link|tech|cloud)\b",
    re.IGNORECASE,
)

# Publisher/analytics/asset host fragments ignored as malicious indicators.
_BENIGN_HOST_FRAGMENTS = (
    "cisa.gov", "nist.gov", "google.com", "googleapis.com", "gstatic.com",
    "facebook.com", "twitter.com", "x.com", "linkedin.com", "youtube.com",
    "github.com", "cloudflare.com", "wordpress.com", "w.org", "doubleclick.net",
    "google-analytics.com", "googletagmanager.com", "facebook.net",
)
_BENIGN_PATH_EXTENSIONS = (".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg",
                           ".ico", ".woff", ".woff2", ".ttf", ".webp")
_BENIGN_PATH_FRAGMENTS = ("/wp-content/", "/wp-includes/", "/assets/", "/static/",
                          "/analytics", "/ads/", "/track", "/cdn-cgi/")


def _is_defanged(raw: str) -> bool:
    return bool(_DEFANG_HTTP.search(raw) or _DEFANG_DOT.search(raw) or _DEFANG_AT.search(raw))


def _defang(value: str) -> str:
    """Produce a defanged form for safe display (never the reverse)."""
    # Deterministic defang for safe display: scheme -> hxxp(s), @ -> [@],
    # dots in the host portion -> [.]. Only used for display; normalized value
    # on the Indicator stays clean.
    out = value.replace("http://", "hxxp://").replace("https://", "hxxps://")
    out = out.replace("@", "[@]")
    try:
        parsed = urlparse(out.replace("hxxp", "http"))
        host = parsed.hostname
    except ValueError:
        host = None
    if host:
        defanged_host = host.replace(".", "[.]")
        out = out.replace(host, defanged_host, 1)
    elif "://" not in out:
        # Bare IP/domain (no scheme): defang all dots. Emails handled via [@].
        if "@" not in out:
            out = out.replace(".", "[.]")
    return out


def _normalized_host(host: str) -> str:
    return host.lower().rstrip(".")


def _is_benign_url(url: str) -> bool:
    """Filter navigation/publisher/analytics/asset URLs (§14.3)."""
    try:
        parsed = urlparse(url.replace("hxxp", "http"))
    except ValueError:
        return True
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()
    # Match the exact host or a subdomain of a known benign publisher/analytics host.
    if any(host == frag or host.endswith("." + frag) for frag in _BENIGN_HOST_FRAGMENTS):
        return True
    if any(path.endswith(ext) for ext in _BENIGN_PATH_EXTENSIONS):
        return True
    if any(frag in path for frag in _BENIGN_PATH_FRAGMENTS):
        return True
    return False


def _is_public_ipv4(value: str) -> bool:
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return False
    return not (addr.is_private or addr.is_loopback or addr.is_link_local
                or addr.is_multicast or addr.is_reserved or addr.is_unspecified)


@dataclass
class IndicatorAccumulator:
    counts: dict[tuple[str, str], dict] = field(default_factory=dict)

    def add(self, kind: IndicatorType, observed: str, normalized: str, fld: str,
            span: str, defanged: bool) -> None:
        key = (kind.value, normalized)
        entry = self.counts.get(key)
        if entry is None:
            self.counts[key] = {
                "kind": kind, "observed": observed, "normalized": normalized,
                "field": fld, "span": span, "defanged": defanged, "count": 1,
            }
        else:
            entry["count"] += 1
            if not entry["defanged"] and defanged:
                entry["defanged"] = True


def extract_indicators(title: str, text: str) -> list[ExtractedItem]:
    """Conservatively extract indicator candidates with context filtering (§14.3)."""
    combined = f"{title}\n{text}" if text else title
    acc = IndicatorAccumulator()

    for fld_name, content in ((ArticleField.TITLE, title), (ArticleField.TEXT, text or "")):
        if not content:
            continue
        # Unfold defanged forms so domains/URLs are recognized, while the
        # observed form retains the defanging (§14.3).
        original_content = content
        unfolded, content_was_defanged = _unfold_defanged(content)
        content = unfolded

        # Hashes first (avoid IP/hash overlap is not an issue; distinct patterns).
        for m in _SHA256_RE.finditer(content):
            acc.add(IndicatorType.SHA256, m.group(0), m.group(0).lower(), fld_name,
                    _bounded(content, m), False)
        for m in _SHA1_RE.finditer(content):
            v = m.group(0)
            if _SHA256_RE.search(v):  # skip if part of a longer hash
                continue
            acc.add(IndicatorType.SHA1, v, v.lower(), fld_name, _bounded(content, m), False)
        for m in _MD5_RE.finditer(content):
            v = m.group(0)
            if _SHA1_RE.search(v) or _SHA256_RE.search(v):
                continue
            acc.add(IndicatorType.MD5, v, v.lower(), fld_name, _bounded(content, m), False)

        # Emails (candidate; may be author contact -> low confidence).
        for m in _EMAIL_RE.finditer(content):
            v = m.group(0)
            acc.add(IndicatorType.EMAIL, v, v.lower(), fld_name, _bounded(content, m),
                    _is_defanged(v))

        # URLs.
        for m in _URL_RE.finditer(content):
            raw = m.group(0).rstrip(".,;)")
            if _is_benign_url(raw):
                continue
            normalized = raw.replace("hxxp", "http")
            observed = _observed(original_content, m)
            acc.add(IndicatorType.URL, observed, normalized, fld_name,
                    _bounded(content, m), _is_defanged(observed))

        # IPv4.
        for m in _IPV4_RE.finditer(content):
            v = m.group(0)
            if _is_public_ipv4(v):
                acc.add(IndicatorType.IPV4, v, v, fld_name, _bounded(content, m), False)

        # Domains (skip if the span is part of an email/URL already captured).
        for m in _TLD_RE.finditer(content):
            v = m.group(0)
            host = _normalized_host(v)
            if any(host == frag or host.endswith("." + frag) for frag in _BENIGN_HOST_FRAGMENTS):
                continue
            if "@" in content[max(0, m.start() - 1):m.start()]:
                continue  # part of an email
            # For domains, derive the observed form directly from the matched value
            # (defanged if the source used defanging) to avoid span artifacts.
            observed = _defang(host) if content_was_defanged else host
            acc.add(IndicatorType.DOMAIN, observed, host, fld_name,
                    _bounded(content, m), content_was_defanged)

    results: list[ExtractedItem] = []
    for (kind_value, normalized), entry in acc.counts.items():
        results.append(ExtractedItem(
            value=entry["observed"], normalized=normalized, kind=kind_value,
            article_field=entry["field"], text_span=entry["span"],
            occurrence_count=entry["count"], confidence_band=ConfidenceBand.LOW,
            defanged_form=_defang(entry["observed"]) if entry["defanged"] else None,
            appeared_defanged=entry["defanged"],
            extra={"malicious": "unconfirmed"},  # never auto-labeled malicious
        ))
    results.sort(key=lambda e: (e.kind, e.normalized))
    return results


def _bounded(content: str, m: re.Match) -> str:
    start = max(0, m.start() - 30)
    end = min(len(content), m.end() + 30)
    return content[start:end].replace("\n", " ").strip()[:240]


def _observed(original_content: str, m: re.Match) -> str:
    """Recover the original (possibly defanged) observed text by span."""
    raw = original_content[m.start():m.end()]
    # Strip boundary defang/punctuation artifacts left by defang unfolding.
    return raw.strip(".[],;:)(").strip()
