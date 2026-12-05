"""Source CRUD operations and validation tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models.source import Source


async def test_create_source(db_session: AsyncSession):
    source = Source(name="Test Feed", source_type="rss", url="https://example.com/feed.xml")
    db_session.add(source)
    await db_session.commit()
    await db_session.refresh(source)
    assert source.id is not None
    assert source.name == "Test Feed"
    assert source.enabled is True


async def test_source_reliability_bounds(db_session: AsyncSession):
    source = Source(name="X", source_type="api", reliability_score=75)
    db_session.add(source)
    await db_session.commit()
    assert source.reliability_score == 75


def test_source_url_validation_rejects_private_ip():
    # Validation fails before any database access.
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/sources",
            json={"name": "Internal", "source_type": "rss", "url": "http://169.254.169.254/latest"},
        )
    assert response.status_code == 422


def test_source_url_validation_rejects_localhost():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/sources",
            json={"name": "Local", "source_type": "website", "url": "http://localhost:8080"},
        )
    assert response.status_code == 422


def test_source_url_validation_accepts_public(client: TestClient):
    response = client.post(
        "/api/v1/sources",
        json={"name": "Public", "source_type": "rss", "url": "https://example.com/feed"},
    )
    assert response.status_code == 201
    assert response.json()["name"] == "Public"
