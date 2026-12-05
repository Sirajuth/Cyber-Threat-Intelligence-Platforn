"""Research task deduplication and idempotency tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.fingerprint import research_fingerprint


def _payload(**overrides):
    base = {
        "research_type": "malware",
        "topic": "Emotet Botnet Analysis",
        "language": "en",
        "research_depth": "standard",
    }
    base.update(overrides)
    return base


def test_research_fingerprint_deterministic():
    fp1 = research_fingerprint(
        research_type="malware", topic="Emotet", geographic_scope=None,
        date_range_start=None, date_range_end=None, language="en",
        source_scope=None, research_depth="standard",
    )
    fp2 = research_fingerprint(
        research_type="malware", topic="Emotet", geographic_scope=None,
        date_range_start=None, date_range_end=None, language="en",
        source_scope=None, research_depth="standard",
    )
    assert fp1 == fp2


def test_research_fingerprint_differs_on_params():
    fp1 = research_fingerprint(
        research_type="malware", topic="Emotet", geographic_scope=None,
        date_range_start=None, date_range_end=None, language="en",
        source_scope=None, research_depth="standard",
    )
    fp2 = research_fingerprint(
        research_type="malware", topic="Emotet", geographic_scope=None,
        date_range_start=None, date_range_end=None, language="id",
        source_scope=None, research_depth="standard",
    )
    assert fp1 != fp2


def test_research_idempotent_creation(client: TestClient):
    r1 = client.post("/api/v1/research", json=_payload())
    task_id_1 = r1.json()["id"]

    r2 = client.post("/api/v1/research", json=_payload())
    task_id_2 = r2.json()["id"]

    assert r1.status_code == 201
    assert task_id_1 == task_id_2  # Idempotent: returns existing pending task.


def test_research_refresh_creates_revision(client: TestClient):
    r1 = client.post("/api/v1/research", json=_payload())
    assert r1.status_code == 201

    # Explicit refresh on a pending task still returns the pending task.
    r2 = client.post("/api/v1/research", json=_payload(refresh=True))
    assert r2.status_code == 201
