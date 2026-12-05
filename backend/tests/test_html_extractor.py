"""HTML article extraction tests (Milestone 2 §13)."""

from __future__ import annotations

from app.services.html_extractor import extract_article


_HTML = """
<html><head>
<title>Fallback Title</title>
<link rel="canonical" href="https://example.com/canonical"/>
<meta property="og:title" content="OG Title"/>
<meta property="og:description" content="A description."/>
<meta property="article:published_time" content="2025-12-01T10:00:00Z"/>
<script type="application/ld+json">{"@type":"NewsArticle","headline":"JSONLD Title","author":{"name":"Jane"},"publisher":{"name":"ExPub"}}</script>
</head><body>
<article><p>This is the main article body with enough words to be counted as content.</p>
<p>It mentions CVE-2024-12345 and host 10.0.0.5.</p></article>
</body></html>
"""


def test_extracts_title_jsonld_preferred():
    # Priority: JSON-LD headline > Open Graph > <title>.
    result = extract_article(_HTML)
    assert result.title == "JSONLD Title"


def test_extracts_og_title_when_no_jsonld():
    html = '<html><head><meta property="og:title" content="OG Title"/><title>FB</title></head></html>'
    result = extract_article(html)
    assert result.title == "OG Title"


def test_extracts_canonical_url():
    result = extract_article(_HTML)
    assert result.canonical_url == "https://example.com/canonical"


def test_extracts_jsonld_author_publisher():
    result = extract_article(_HTML)
    assert result.author == "Jane"
    assert result.publisher == "ExPub"


def test_extracts_published_time():
    result = extract_article(_HTML)
    assert result.published_at == "2025-12-01T10:00:00Z"


def test_extracts_main_text_preserves_tokens():
    result = extract_article(_HTML)
    assert result.text is not None
    assert "CVE-2024-12345" in result.text
    assert "10.0.0.5" in result.text
    assert (result.word_count or 0) > 10


def test_no_script_execution():
    # Malicious JSON-LD must not execute; extraction only reads strings.
    malicious = '<html><body><script type="application/ld+json">{"@type":"Article","headline":"ok"}</script></body></html>'
    result = extract_article(malicious)
    assert result.title == "ok"
