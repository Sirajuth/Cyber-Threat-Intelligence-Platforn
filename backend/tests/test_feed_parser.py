"""RSS/Atom feed parsing tests using local fixtures (Milestone 2 §12/§21)."""

from __future__ import annotations

from pathlib import Path

from app.services.feed_parser import parse_feed

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_valid_rss_parses_entries():
    result = parse_feed(_load("valid_rss.xml"))
    assert result.title == "Security Advisories Feed"
    assert len(result.entries) == 2
    first = result.entries[0]
    assert first.url == "https://example.com/advisory-1"
    assert first.guid == "adv-1"
    assert first.title == "CVE-2024-12345 in OpenSSL"
    assert first.published_at is not None
    assert "CVE-2024-12345" in (first.summary or "")


def test_valid_rss_author():
    result = parse_feed(_load("valid_rss.xml"))
    assert result.entries[1].author == "Reporter A"


def test_valid_atom_parses_entries():
    result = parse_feed(_load("valid_atom.xml"))
    assert len(result.entries) == 1
    entry = result.entries[0]
    assert entry.url == "https://example.org/apt-1"
    assert entry.guid == "urn:entry-1"
    assert entry.author == "Analyst B"
    assert entry.published_at is not None
    assert entry.updated_at is not None


def test_empty_feed_has_no_entries():
    result = parse_feed(_load("empty_feed.xml"))
    assert result.entries == []


def test_malformed_feed_does_not_raise():
    result = parse_feed(_load("malformed_feed.xml"))
    # bozo True; entries salvaged (likely empty), but never raises.
    assert isinstance(result.entries, list)


def test_malformed_entry_skipped_but_good_entry_kept():
    result = parse_feed(_load("malformed_entry.xml"))
    urls = [e.url for e in result.entries]
    assert "https://e.com/good" in urls


def test_publication_time_preserved_separately():
    result = parse_feed(_load("valid_rss.xml"))
    # published_at is set from pubDate; discovery time is assigned by caller.
    assert all(e.published_at is not None for e in result.entries)
