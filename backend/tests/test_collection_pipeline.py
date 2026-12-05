"""Collection pipeline integration tests (Milestone 2 §16/§21).

Covers idempotent run creation, exact-duplicate article handling, provenance
observations, and executor behavior using a real (in-memory) DB session.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.article import Article
from app.models.article_observation import ArticleObservation
from app.models.collection_job import CollectionJob
from app.models.enums import CollectionStatus, CollectionTrigger, SourceType
from app.models.outbox_event import OutboxEvent
from app.models.source import Source
from app.services.collection.executor import execute_run
from app.services.collection.ingest import IncomingItem, ingest_item
from app.services.collection.runner import create_run, run_identity_key


async def _make_source(session: AsyncSession, **overrides) -> Source:
    params = {"name": "Test RSS", "source_type": SourceType.RSS,
              "feed_url": "https://example.com/feed.xml", "status": "active"}
    params.update(overrides)
    source = Source(**params)
    session.add(source)
    await session.flush()
    return source


async def test_run_creation_idempotent(db_session: AsyncSession):
    source = await _make_source(db_session)
    run1, created1 = await create_run(db_session, source=source,
                                      trigger=CollectionTrigger.MANUAL)
    run2, created2 = await create_run(db_session, source=source,
                                      trigger=CollectionTrigger.MANUAL)
    assert created1 is True
    assert run1.id == run2.id  # same identity returns existing pending run
    assert created2 is False


async def test_run_persists_outbox_atomically(db_session: AsyncSession):
    source = await _make_source(db_session)
    run, _ = await create_run(db_session, source=source, trigger=CollectionTrigger.MANUAL)
    # Outbox event persisted alongside the run.
    count = (await db_session.execute(
        select(func.count()).select_from(OutboxEvent)
        .where(OutboxEvent.aggregate_id == run.id)
    )).scalar_one()
    assert count == 1


async def test_refresh_creates_new_run(db_session: AsyncSession):
    source = await _make_source(db_session)
    run1, _ = await create_run(db_session, source=source, trigger=CollectionTrigger.MANUAL)
    run1.status = CollectionStatus.COMPLETED
    run2, created = await create_run(db_session, source=source,
                                     trigger=CollectionTrigger.MANUAL, refresh=True)
    assert created is True
    assert run2.id != run1.id


async def test_completed_run_not_reclaimed(db_session: AsyncSession):
    source = await _make_source(db_session)
    run, _ = await create_run(db_session, source=source, trigger=CollectionTrigger.MANUAL)
    run.status = CollectionStatus.COMPLETED
    from app.services.collection.runner import claim_run
    claimed = await claim_run(db_session, run_id=run.id)
    assert claimed is None


async def test_exact_duplicate_updates_observation(db_session: AsyncSession):
    source = await _make_source(db_session)
    run, _ = await create_run(db_session, source=source, trigger=CollectionTrigger.MANUAL)
    run.status = CollectionStatus.RUNNING

    item = IncomingItem(url="https://example.com/article?utm_source=x", title="T")
    out1 = await ingest_item(db_session, item=item, source_id=source.id,
                             collection_job_id=run.id)
    assert out1.action == "created"

    # Same article via a differently-normalized URL -> observation update, no new article.
    item2 = IncomingItem(url="https://example.com/article", title="T")
    out2 = await ingest_item(db_session, item=item2, source_id=source.id,
                             collection_job_id=run.id)
    assert out2.action == "observation_updated"

    count = (await db_session.execute(select(func.count()).select_from(Article))).scalar_one()
    assert count == 1  # no duplicate article

    obs_count = (await db_session.execute(
        select(func.count()).select_from(ArticleObservation)
    )).scalar_one()
    assert obs_count == 1  # single observation, count incremented


async def test_independent_publishers_remain_separate(db_session: AsyncSession):
    source_a = await _make_source(db_session, name="Pub A",
                                  feed_url="https://a.com/feed.xml")
    source_b = await _make_source(db_session, name="Pub B",
                                  feed_url="https://b.com/feed.xml")
    run, _ = await create_run(db_session, source=source_a, trigger=CollectionTrigger.MANUAL)
    run.status = CollectionStatus.RUNNING

    item_a = IncomingItem(url="https://a.com/story", title="Incident X")
    item_b = IncomingItem(url="https://b.com/report", title="Incident X reported")
    await ingest_item(db_session, item=item_a, source_id=source_a.id,
                      collection_job_id=run.id)
    await ingest_item(db_session, item=item_b, source_id=source_b.id,
                      collection_job_id=run.id)

    count = (await db_session.execute(select(func.count()).select_from(Article))).scalar_one()
    assert count == 2  # independent evidence preserved


async def test_executor_completes_rss_run(db_session: AsyncSession, monkeypatch):
    source = await _make_source(db_session, feed_url="https://example.com/feed.xml")
    run, _ = await create_run(db_session, source=source, trigger=CollectionTrigger.MANUAL)

    # Stub HTTP fetch to return the local valid RSS fixture (no network).
    from pathlib import Path
    fixture = (Path(__file__).parent / "fixtures" / "valid_rss.xml").read_bytes()

    class FakeClient:
        async def fetch(self, url, **kwargs):
            from app.services.http_client import FetchResult
            return FetchResult(final_url=url, content=fixture, content_type="application/rss+xml",
                               status=200, size_bytes=len(fixture), duration_ms=5,
                               redirect_count=0)

        async def aclose(self):
            return None

    import app.services.collection.executor as ex
    monkeypatch.setattr(ex, "SafeHTTPClient", lambda **kw: FakeClient())

    factory = async_sessionmaker(db_session.bind, class_=AsyncSession, expire_on_commit=False)
    result = await execute_run(str(run.id), session_factory=factory)
    assert result["status"] == "completed"
    assert result["created"] == 2

    # Articles persisted and run marked completed.
    articles = (await db_session.execute(select(func.count()).select_from(Article))).scalar_one()
    assert articles == 2
    await db_session.refresh(run)
    assert run.status == CollectionStatus.COMPLETED


def test_run_identity_uses_business_fields():
    k1 = run_identity_key("src-1", "manual")
    k2 = run_identity_key("src-1", "manual")
    k3 = run_identity_key("src-2", "manual")
    assert k1 == k2
    assert k1 != k3
