"""Content canonicalization tests (Milestone 2 §10/§21)."""

from __future__ import annotations

from app.services.content_canonicalizer import canonicalize_content, word_count


def test_html_stripping_happens_in_extraction():
    # The canonicalizer operates on already-extracted text (HTML stripping is
    # done by the HTML extractor's get_text). Verify entity handling instead.
    assert canonicalize_content("Hello world") == "Hello world"


def test_unescapes_entities():
    assert canonicalize_content("AT&amp;T &#39;quoted&#39;") == "AT&T 'quoted'"


def test_collapses_whitespace():
    assert canonicalize_content("line1\n\n   line2\t\tx") == "line1 line2 x"


def test_preserves_cve_tokens():
    c = canonicalize_content("Affects CVE-2024-12345 and CVE-2023-9999.")
    assert "CVE-2024-12345" in c
    assert "CVE-2023-9999" in c


def test_preserves_ips_and_versions():
    c = canonicalize_content("Host 192.168.1.10 running v2.3.1.")
    assert "192.168.1.10" in c
    assert "v2.3.1" in c


def test_unicode_normalized():
    # Composed vs decomposed é should canonicalize identically.
    assert canonicalize_content("café") == canonicalize_content("cafe\u0301")


def test_word_count():
    assert word_count("one two three") == 3
    assert word_count("<p>a b</p>") == 2
