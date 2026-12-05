"""Deterministic URL normalization for duplicate prevention (Milestone 2 §10).

Produces a canonical form of a URL so that the same resource reached via
different-but-equivalent URLs maps to a single url_fingerprint. Normalization is
conservative: query parameters that may affect article content are preserved.
"""

from __future__ import annotations

from urllib.parse import parse_qsl, quote, unquote_to_bytes, urlencode, urlparse, urlunparse

# Maximum accepted URL length (reject unreasonably long URLs).
MAX_URL_LENGTH = 2048

# Approved tracking parameters removed during normalization. utm_* is matched by
# prefix; the rest are exact (case-insensitive) matches.
TRACKING_PARAM_PREFIXES = ("utm_",)
TRACKING_PARAMS_EXACT = frozenset(
    {
        "fbclid",
        "gclid",
        "mc_cid",
        "mc_eid",
        "ref",
        "referrer",
        "cmpid",
        "ns_mchannel",
        "ns_campaign",
        "s_id",
    }
)

# Query parameters that commonly affect article content and must be preserved
# even though they look session-ish. (Defensive allowlist.)
_CONTENT_PARAMS_HINT = frozenset({"id", "p", "page", "story", "article", "slug", "post"})


class URLNormalizationError(ValueError):
    """Raised when a URL cannot be safely normalized."""


def _is_tracking_param(name: str) -> bool:
    lowered = name.lower()
    if lowered in TRACKING_PARAMS_EXACT:
        return True
    return any(lowered.startswith(prefix) for prefix in TRACKING_PARAM_PREFIXES)


def _normalize_percent_encoding(value: str) -> str:
    """Normalize percent-encoding: decode then re-encode consistently.

    Decodes all percent-encoded bytes then re-encodes deterministically. The
    path separator '/' is kept literal (safe) so path structure is preserved;
    everything else that must be encoded is encoded consistently.
    """
    if not value:
        return value
    # Decode all percent-encoded bytes first.
    decoded = unquote_to_bytes(value)
    try:
        text = decoded.decode("utf-8")
    except UnicodeDecodeError:
        # Not valid UTF-8; keep the raw percent-encoding of the bytes.
        return quote(decoded, safe="")
    # Re-encode, preserving '/' (path separator) and unreserved chars literally.
    return quote(text, safe="/")


def _normalize_host(host: str) -> str:
    """Lowercase and normalize internationalized domain names (IDN) safely."""
    lowered = host.lower().rstrip(".")
    if not lowered:
        return ""
    try:
        # IDNA encoding normalizes Unicode domains to punycode form.
        ascii_host = lowered.encode("idna").decode("ascii")
    except UnicodeError:
        # Fall back to the lowercased host if IDNA processing fails.
        ascii_host = lowered
    return ascii_host


def normalize_url(url: str | None) -> str:
    """Return the canonical normalized form of a URL.

    Raises URLNormalizationError for empty/oversized/invalid URLs.
    """
    if not url or not url.strip():
        raise URLNormalizationError("URL must not be empty.")

    candidate = url.strip()
    if len(candidate) > MAX_URL_LENGTH:
        raise URLNormalizationError(f"URL exceeds maximum length of {MAX_URL_LENGTH}.")

    if "://" not in candidate:
        candidate = f"https://{candidate}"

    parsed = urlparse(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise URLNormalizationError(f"Unsupported scheme: {scheme!r}")

    host = _normalize_host(parsed.hostname or "")
    if not host:
        raise URLNormalizationError("URL must include a hostname.")

    port = parsed.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None

    netloc = host if port is None else f"{host}:{port}"

    # Normalize path: empty -> "/", collapse trailing slash (except root).
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    path = _normalize_percent_encoding(path)

    # Normalize query: drop tracking params, sort, consistent encoding.
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not _is_tracking_param(k)
    ]
    query = urlencode(sorted(query_pairs), quote_via=quote)

    # Fragment is dropped (client-side only, never affects content).
    return urlunparse((scheme, netloc, path, "", query, ""))
