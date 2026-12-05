"""RSS 2.0 and Atom feed parsing (Milestone 2 §12).

Wraps feedparser to produce a normalized list of feed entries. Malformed
individual entries are skipped without failing the whole feed. Publication time
is kept separate from discovery time (discovery assigned by the caller).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import feedparser
import structlog

logger = structlog.get_logger(__name__)


@dataclass
class FeedEntry:
    """A normalized feed entry. Fields are None when the feed omits them."""

    guid: str | None = None
    url: str | None = None
    title: str | None = None
    author: str | None = None
    published_at: datetime | None = None
    updated_at: datetime | None = None
    summary: str | None = None
    content: str | None = None


@dataclass
class FeedParseResult:
    title: str | None
    entries: list[FeedEntry]
    bozo: bool  # True if feedparser flagged the feed as malformed


def _to_datetime(value: object) -> datetime | None:
    """Convert a feedparser date struct/time to an aware UTC datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif hasattr(value, "tm_year"):
        try:
            dt = datetime(*value[:6], tzinfo=timezone.utc)
        except (ValueError, TypeError):
            return None
    else:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _entry_url(entry: dict) -> str | None:
    """Extract the canonical entry URL from link/links."""
    link = entry.get("link")
    if link:
        return str(link).strip() or None
    links = entry.get("links") or []
    for candidate in links:
        rel = candidate.get("rel")
        href = candidate.get("href")
        if href and rel in (None, "alternate"):
            return str(href).strip() or None
    return None


def _entry_content(entry: dict) -> str | None:
    """Prefer full content over summary."""
    content_list = entry.get("content") or []
    for item in content_list:
        value = item.get("value")
        if value:
            return str(value)
    summary = entry.get("summary")
    return str(summary) if summary else None


def parse_feed(raw_bytes: bytes | str) -> FeedParseResult:
    """Parse RSS/Atom bytes into a normalized result.

    Never raises for malformed feeds; returns bozo=True and whatever entries
    could be salvaged. Individually malformed entries are skipped.
    """
    parsed = feedparser.parse(raw_bytes)

    title = None
    feed_info = parsed.get("feed") or {}
    if feed_info.get("title"):
        title = str(feed_info["title"])

    entries: list[FeedEntry] = []
    for raw in parsed.get("entries") or []:
        try:
            url = _entry_url(raw)
            guid = raw.get("id") or raw.get("guid")
            title_val = raw.get("title")
            author = raw.get("author")
            entry = FeedEntry(
                guid=str(guid) if guid else None,
                url=url,
                title=str(title_val) if title_val else None,
                author=str(author) if author else None,
                published_at=_to_datetime(raw.get("published_parsed")),
                updated_at=_to_datetime(raw.get("updated_parsed")),
                summary=str(raw["summary"]) if raw.get("summary") else None,
                content=_entry_content(raw),
            )
            # Skip entries with neither URL nor GUID (nothing to identify).
            if entry.url or entry.guid:
                entries.append(entry)
        except Exception as exc:  # noqa: BLE001 - skip malformed entry (§12)
            logger.warning("feed_entry_parse_failed", error=str(exc))
            continue

    return FeedParseResult(title=title, entries=entries, bozo=bool(parsed.get("bozo")))
