"""Article ingestion: normalization, fingerprinting, dedup, provenance (§9/§10).

This module owns the decision of whether an incoming item creates a new Article,
updates an existing one, or is recorded as an observation on an existing article.
Exact-duplicate prevention relies on database constraints (unique url_fingerprint)
plus transactional handling -- not just Python-level existence checks.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.article import Article
from app.models.article_observation import ArticleObservation
from app.models.collection_job import CollectionJob
from app.services.content_canonicalizer import canonicalize_content, word_count
from app.services.similarity import content_simhash
from app.services.url_normalizer import normalize_url

logger = structlog.get_logger(__name__)


@dataclass
class IncomingItem:
    """A candidate article observed by a source during a collection run."""

    url: str | None
    title: str | None
    guid: str | None = None
    author: str | None = None
    published_at: datetime | None = None
    summary: str | None = None
    text: str | None = None
    canonical_url: str | None = None
    language: str = "en"
    publisher: str | None = None
    feed_entry_id: str | None = None


@dataclass
class IngestOutcome:
    """Result of ingesting one item. One of: created/updated/duplicate."""

    action: str  # "created" | "observation_updated" | "exact_duplicate"
    article: Article


async def ingest_item(
    session: AsyncSession,
    *,
    item: IncomingItem,
    source_id,
    collection_job_id,
    now: datetime | None = None,
) -> IngestOutcome:
    """Ingest one candidate item with dedup and provenance.

    Resolution order:
    1. Match by url_fingerprint (normalized URL). If found -> update observation.
    2. Else create a new Article (DB unique constraint guards races) + observation.
    Content fingerprint is stored but is NOT a uniqueness constraint, because
    identical content at different URLs must preserve separate provenance.
    """
    now = now or datetime.now(timezone.utc)

    normalized = None
    url_fp = None
    if item.url:
        normalized = normalize_url(item.url)
        from app.services.fingerprint import _sha256

        url_fp = _sha256(normalized)

    canonical_text = canonicalize_content(item.text or item.summary or "")
    content_fp = None
    simhash_value = None
    if canonical_text:
        from app.services.fingerprint import _sha256

        content_fp = _sha256(canonical_text)
        simhash_value = content_simhash(canonical_text)

    existing: Article | None = None
    if url_fp is not None:
        result = await session.execute(
            select(Article).where(Article.url_fingerprint == url_fp)
        )
        existing = result.scalar_one_or_none()

    if existing is not None:
        # Same normalized URL: update last-observed + enrich sparse fields.
        existing.last_observed_at = now
        _enrich(existing, item, canonical_text, content_fp, simhash_value)
        await _record_observation(
            session,
            article_id=existing.id,
            source_id=source_id,
            collection_job_id=collection_job_id,
            observed_url=item.url,
            feed_entry_id=item.feed_entry_id,
            now=now,
        )
        return IngestOutcome(action="observation_updated", article=existing)

    article = Article(
        source_id=source_id,
        title=item.title or "(untitled)",
        url=item.url,
        canonical_url=item.canonical_url,
        normalized_url=normalized,
        url_fingerprint=url_fp,
        author=item.author,
        publisher=item.publisher,
        language=item.language,
        excerpt=item.summary,
        content=item.text,
        normalized_text=canonical_text or None,
        content_fingerprint=content_fp,
        word_count=word_count(canonical_text) if canonical_text else None,
        published_at=item.published_at,
        discovered_at=now,
        last_observed_at=now,
        status="new",
        extra_metadata={"simhash": str(simhash_value)} if simhash_value is not None else None,
    )
    session.add(article)
    # Flush to obtain the article PK before inserting the observation.
    await session.flush()

    await _record_observation(
        session,
        article_id=article.id,
        source_id=source_id,
        collection_job_id=collection_job_id,
        observed_url=item.url,
        feed_entry_id=item.feed_entry_id,
        now=now,
    )
    return IngestOutcome(action="created", article=article)


def _enrich(
    article: Article,
    item: IncomingItem,
    canonical_text: str,
    content_fp: str | None,
    simhash_value: int | None,
) -> None:
    """Fill in sparse fields on an existing article without overwriting knowns."""
    if content_fp and not article.content_fingerprint:
        article.content_fingerprint = content_fp
    if canonical_text and not article.normalized_text:
        article.normalized_text = canonical_text
    if item.title and article.title == "(untitled)":
        article.title = item.title
    if item.author and not article.author:
        article.author = item.author
    if item.publisher and not article.publisher:
        article.publisher = item.publisher
    if item.published_at and not article.published_at:
        article.published_at = item.published_at
    if canonical_text and article.word_count in (None, 0):
        article.word_count = word_count(canonical_text)


async def _record_observation(
    session: AsyncSession,
    *,
    article_id,
    source_id,
    collection_job_id,
    observed_url: str | None,
    feed_entry_id: str | None,
    now: datetime,
) -> None:
    """Create or update the observation record for this article+source."""
    result = await session.execute(
        select(ArticleObservation).where(
            ArticleObservation.article_id == article_id,
            ArticleObservation.source_id == source_id,
        )
    )
    observation = result.scalar_one_or_none()
    if observation is not None:
        observation.last_seen_at = now
        observation.observation_count = (observation.observation_count or 1) + 1
    else:
        session.add(
            ArticleObservation(
                article_id=article_id,
                source_id=source_id,
                collection_job_id=collection_job_id,
                observed_url=observed_url,
                feed_entry_id=feed_entry_id,
                first_seen_at=now,
                last_seen_at=now,
                observation_count=1,
            )
        )
