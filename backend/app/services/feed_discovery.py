"""Bounded feed discovery (Milestone 2 §18).

Inspects ONLY the submitted page plus a small bounded set of conventional feed
URL candidates (e.g. /feed, /rss, /atom.xml) and any <link rel=alternate> feed
links found on that single page. Never crawls the whole domain.

Discovery is intentionally lightweight and safe: it uses the SSRF-hardened
SafeHTTPClient, enforces the global content-type allowlist and size cap, and
stops after inspecting MAX_CANDIDATES pages.
"""

from __future__ import annotations

from urllib.parse import urljoin, urlparse

import structlog
from bs4 import BeautifulSoup

from app.security.url_validator import validate_external_url
from app.services.http_client import SafeHTTPClient

logger = structlog.get_logger(__name__)

# Bounded number of conventional candidates to probe beyond the submitted page.
MAX_CANDIDATES = 6

# Conventional feed paths probed when the page itself does not advertise feeds.
_COMMON_FEED_PATHS = ("/feed", "/rss", "/rss.xml", "/atom.xml", "/feeds/posts/default", "/index.xml")

_FEED_TYPES = ("rss", "atom", "feed")


async def discover_feeds(page_url: str) -> list[dict[str, str]]:
    """Discover candidate RSS/Atom feed URLs from a single page.

    Returns a de-duplicated list of {url, type, source} dicts. Never crawls
    beyond the submitted page and the bounded conventional candidates.
    """
    validated_page = validate_external_url(page_url)
    client = SafeHTTPClient()
    found: dict[str, dict[str, str]] = {}

    try:
        page = await client.fetch(validated_page)
    finally:
        await client.aclose()

    # 1) Feed links advertised on the page itself (<link rel=alternate>).
    try:
        soup = BeautifulSoup(page.content.decode("utf-8", errors="replace"), "lxml")
        for link in soup.find_all("link", attrs={"rel": "alternate"}):
            link_type = (link.get("type") or "").lower()
            href = link.get("href")
            if not href or not any(t in link_type for t in _FEED_TYPES):
                continue
            feed_url = urljoin(str(page.final_url), href)
            feed_url = validate_external_url(feed_url)
            found[feed_url] = {"url": feed_url, "type": _classify(link_type), "source": "page_link"}
    except Exception as exc:  # noqa: BLE001 - page parse failure is non-fatal
        logger.debug("feed_discovery_page_parse_failed", error=str(exc))

    # 2) Conventional candidate paths (bounded), only if none advertised.
    if not found:
        parsed = urlparse(str(page.final_url))
        base = f"{parsed.scheme}://{parsed.netloc}"
        for path in _COMMON_FEED_PATHS[:MAX_CANDIDATES]:
            candidate = validate_external_url(urljoin(base, path))
            if candidate in found:
                continue
            probe_client = SafeHTTPClient()
            try:
                probe = await probe_client.fetch(candidate)
            except Exception:  # noqa: BLE001 - candidate may 404; skip silently
                continue
            finally:
                await probe_client.aclose()
            ctype = (probe.content_type or "").lower()
            if any(t in ctype for t in _FEED_TYPES) or "xml" in ctype:
                found[candidate] = {
                    "url": candidate,
                    "type": _classify(ctype),
                    "source": "conventional_path",
                }
            if len(found) >= MAX_CANDIDATES:
                break

    return list(found.values())[:MAX_CANDIDATES]


def _classify(content_type: str) -> str:
    lowered = content_type.lower()
    if "atom" in lowered:
        return "atom"
    if "feed+json" in lowered:
        return "jsonfeed"
    return "rss"
