"""Application startup and health endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_app_creates():
    assert app.title == "CTI Platform API"
    assert app.version == "0.1.0"


def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert "environment" in data


def test_openapi_schema_generated():
    with TestClient(app) as client:
        response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "paths" in schema
    # Verify key endpoints are documented.
    expected = ["/health", "/api/v1/sources", "/api/v1/research", "/api/v1/reports"]
    for path in expected:
        assert path in schema["paths"], f"Missing {path} in OpenAPI schema"
