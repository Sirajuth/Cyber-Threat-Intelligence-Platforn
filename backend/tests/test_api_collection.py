"""API endpoint tests for collection features (Milestone 2 §18/§21)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.collection_job import CollectionJob
from app.models.enums import CollectionStatus, CollectionTrigger, SourceType
from app.models.source import Source


def test_create_rss_source(client: TestClient):
    r = client.post("/api/v1/sources", json={
        "name": "CISA Advisories", "source_type": "rss",
        "feed_url": "https://www.cisa.gov/feed", "reliability_tier": "authoritative",
    })
    assert r.status_code == 201
    body = r.json()
    assert body["source_type"] == "rss"
    assert body["feed_url"] == "https://www.cisa.gov/feed"
    assert body["reliability_tier"] == "authoritative"


def test_create_source_rejects_private_url(client: TestClient):
    r = client.post("/api/v1/sources", json={
        "name": "Bad", "source_type": "rss", "feed_url": "http://10.0.0.1/feed",
    })
    assert r.status_code == 422


def test_source_enable_pause(client: TestClient):
    created = client.post("/api/v1/sources", json={
        "name": "S", "source_type": "rss", "feed_url": "https://x.com/feed",
    }).json()
    sid = created["id"]

    paused = client.post(f"/api/v1/sources/{sid}/pause")
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    enabled = client.post(f"/api/v1/sources/{sid}/enable")
    assert enabled.status_code == 200
    assert enabled.json()["status"] == "active"


def test_manual_collect_triggers_run(client: TestClient):
    created = client.post("/api/v1/sources", json={
        "name": "Collect", "source_type": "rss", "feed_url": "https://x.com/feed",
    }).json()
    sid = created["id"]
    r = client.post(f"/api/v1/sources/{sid}/collect")
    assert r.status_code == 202
    body = r.json()
    assert "run_id" in body
    assert body["created"] is True

    # Second call returns the same pending run (idempotent).
    r2 = client.post(f"/api/v1/sources/{sid}/collect")
    assert r2.json()["run_id"] == body["run_id"]


def test_submit_url_async(client: TestClient):
    r = client.post("/api/v1/intelligence/submit-url",
                    json={"url": "https://example.com/article"})
    assert r.status_code == 202
    assert r.json()["status"] == "accepted"


def test_submit_url_rejects_private(client: TestClient):
    r = client.post("/api/v1/intelligence/submit-url",
                    json={"url": "http://169.254.169.254/latest"})
    assert r.status_code == 422


def test_manual_entry_creates_article(client: TestClient):
    r = client.post("/api/v1/intelligence/manual-entry", json={
        "title": "Manual article",
        "url": "https://example.com/manual",
        "text": "Some manual content " * 10,
    })
    assert r.status_code == 201
    assert "ingested" in r.json()["message"].lower()


def test_list_collection_runs(client: TestClient):
    r = client.get("/api/v1/collection-runs")
    assert r.status_code == 200
    assert "items" in r.json()
    assert "total" in r.json()


async def test_run_retry_cancel_state_rules(client: TestClient, db_session: AsyncSession):
    # Create a COMPLETED run directly; retry should 409 (not retryable).
    source = Source(name="S", source_type=SourceType.RSS,
                    feed_url="https://x.com/feed", status="active")
    db_session.add(source)
    await db_session.flush()
    run = CollectionJob(source_id=source.id, trigger=CollectionTrigger.MANUAL,
                        status=CollectionStatus.COMPLETED)
    db_session.add(run)
    await db_session.commit()

    r = client.post(f"/api/v1/collection-runs/{run.id}/retry")
    assert r.status_code == 409

    r = client.post(f"/api/v1/collection-runs/{run.id}/cancel")
    assert r.status_code == 409  # completed cannot be cancelled


def test_invalid_page_size_rejected(client: TestClient):
    r = client.get("/api/v1/articles", params={"limit": 10000})
    assert r.status_code == 422


def test_invalid_sort_rejected(client: TestClient):
    r = client.get("/api/v1/articles", params={"sort": "DROP TABLE;--"})
    # Invalid sort must not error the server (either 422 or ignored safely).
    assert r.status_code in (200, 422)
