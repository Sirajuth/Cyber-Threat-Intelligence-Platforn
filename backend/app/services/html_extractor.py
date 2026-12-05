"""Deterministic HTML article metadata/text extraction (Milestone 2 §13).

Extracts metadata from trusted structural locations (canonical link, Open Graph,
JSON-LD, HTML title, meta description, <article>, main-content fallback) treating
all extracted values as untrusted data. No JavaScript is executed and nothing
from the page is ever evaluated.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from bs4 import BeautifulSoup

from app.services.content_canonicalizer import canonicalize_content, word_count


@dataclass
class ExtractedArticle:
    title: str | None = None
    canonical_url: str | None = None
    author: str | None = None
    published_at: str | None = None
    description: str | None = None
    publisher: str | None = None
    text: str | None = None
    word_count: int | None = None


def _meta(soup: BeautifulSoup, *names: str) -> str | None:
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find(
            "meta", attrs={"name": name}
        )
        if tag and tag.get("content"):
            return tag["content"].strip()
    return None


def _jsonld_fields(soup: BeautifulSoup) -> dict[str, str]:
    """Extract selected fields from JSON-LD Article objects (untrusted)."""
    fields: dict[str, str] = {}
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or "{}")
        except (json.JSONDecodeError, TypeError):
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            t = str(item.get("@type", "")).lower()
            if "article" in t or "newsarticle" in t or "blogposting" in t:
                if "headline" in item and "title" not in fields:
                    fields["title"] = str(item["headline"])
                if "datePublished" in item and "published_at" not in fields:
                    fields["published_at"] = str(item["datePublished"])
                author = item.get("author")
                if author and "author" not in fields:
                    if isinstance(author, dict):
                        fields["author"] = str(author.get("name", ""))
                    else:
                        fields["author"] = str(author)
                publisher = item.get("publisher")
                if publisher and "publisher" not in fields:
                    if isinstance(publisher, dict):
                        fields["publisher"] = str(publisher.get("name", ""))
                    else:
                        fields["publisher"] = str(publisher)
    return fields


def _main_text(soup: BeautifulSoup) -> str | None:
    """Extract main article text from <article> or heuristics fallback."""
    article = soup.find("article")
    if article is None:
        article = (
            soup.find(attrs={"role": "main"})
            or soup.find("main")
            or soup.find("div", id=re.compile(r"content|main|article", re.I))
        )
    if article is None:
        return None
    # Remove scripts/styles/nav/footer noise before extracting text.
    for tag in article.find_all(["script", "style", "nav", "footer", "aside", "form"]):
        tag.decompose()
    text = article.get_text(separator=" ", strip=True)
    return canonicalize_content(text) or None


def extract_article(html: str, base_url: str | None = None) -> ExtractedArticle:
    """Extract article metadata and main text from server-rendered HTML."""
    soup = BeautifulSoup(html, "lxml")

    # Canonical URL from <link rel=canonical>.
    canonical = soup.find("link", attrs={"rel": "canonical"})
    canonical_url = canonical.get("href").strip() if canonical and canonical.get("href") else None

    title = _meta(soup, "og:title", "twitter:title")
    if not title and soup.title and soup.title.string:
        title = soup.title.string.strip()

    description = _meta(soup, "og:description", "description", "twitter:description")
    publisher = _meta(soup, "og:site_name")

    jsonld = _jsonld_fields(soup)
    title = jsonld.get("title") or title
    author = jsonld.get("author") or _meta(soup, "article:author", "author")
    published_at = jsonld.get("published_at") or _meta(
        soup, "article:published_time", "datePublished", "pubdate"
    )
    publisher = jsonld.get("publisher") or publisher

    text = _main_text(soup)

    return ExtractedArticle(
        title=title,
        canonical_url=canonical_url,
        author=author or None,
        published_at=published_at,
        description=description,
        publisher=publisher,
        text=text,
        word_count=word_count(text) if text else None,
    )
