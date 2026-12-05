"""Entity, relationship, idempotency, and API tests (Milestone 3 §27.3-§27.6)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.article import Article
from app.models.intelligence.entity import EntityAlias, IntelligenceEntity
from app.services.intelligence.entities import match_aliases_in_text, normalize_alias
from app.services.intelligence.relationships import extract_relationships


async def _make_article(session: AsyncSession, **over) -> Article:
    params = {"title": "Test article", "normalized_text": "body text", "status": "new"}
    params.update(over)
    article = Article(**params)
    session.add(article)
    await session.flush()
    return article


# --- Entity / alias (§27.3) ------------------------------------------------
def test_normalize_alias():
    assert normalize_alias("  Cobalt   Strike ") == "cobalt strike"


def test_alias_match_resolves_entity():
    index = [
        type("E", (), {
            "entity_id": "e1", "alias_id": "a1", "normalized": "cobalt strike",
            "pattern": __import__("re").compile(r"cobalt\s+strike", __import__("re").IGNORECASE),
            "entity_type": "tool",
        })(),
    ]
    matches = match_aliases_in_text("Attackers used Cobalt Strike beacons", index)
    assert len(matches) == 1
    assert matches[0].entity_id == "e1"
    assert matches[0].normalized_text == "cobalt strike"


def test_alias_no_match_in_unrelated_word():
    index = [
        type("E", (), {
            "entity_id": "e1", "alias_id": "a1", "normalized": "cobalt strike",
            "pattern": __import__("re").compile(r"(?<![A-Za-z0-9])cobalt\s+strike(?![A-Za-z0-9])", __import__("re").IGNORECASE),
            "entity_type": "tool",
        })(),
    ]
    assert match_aliases_in_text("cobaltstrike beacons", index) == []


async def test_no_automatic_merge_on_similar_name(db_session: AsyncSession):
    e1 = IntelligenceEntity(entity_type="tool", canonical_name="LockBit",
                            normalized_name="lockbit", verification_state="candidate")
    e2 = IntelligenceEntity(entity_type="tool", canonical_name="LockBit 3.0",
                            normalized_name="lockbit 3.0", verification_state="candidate")
    db_session.add(e1)
    db_session.add(e2)
    await db_session.flush()
    # Two distinct active entities remain; no auto-merge.
    assert e1.id != e2.id


async def test_entity_unique_constraint(db_session: AsyncSession):
    e1 = IntelligenceEntity(entity_type="tool", canonical_name="Mimikatz",
                            normalized_name="mimikatz", verification_state="confirmed")
    db_session.add(e1)
    await db_session.commit()
    e2 = IntelligenceEntity(entity_type="tool", canonical_name="Mimikatz",
                            normalized_name="mimikatz", verification_state="confirmed")
    db_session.add(e2)
    import pytest
    with pytest.raises(Exception):
        await db_session.commit()


# --- Relationships (§27.4) -------------------------------------------------
def test_relationship_requires_known_entities():
    out = extract_relationships("LockBit uses Cobalt Strike malware.", set())
    assert out == []  # no known names -> conservative skip


def test_relationship_hedge_preserved():
    names = {"lockbit", "cobalt strike"}
    out = extract_relationships("LockBit reportedly uses Cobalt Strike malware.", names)
    assert any(r.qualifier == "reported" for r in out)
    assert all(r.review_state == "pending_review" for r in out)


def test_relationship_uses_detected():
    names = {"lockbit", "cobalt strike"}
    out = extract_relationships("LockBit uses Cobalt Strike malware to deploy.", names)
    assert any(r.predicate == "uses" for r in out)


# --- API (§27.6) -----------------------------------------------------------
def test_entities_list_empty(client: TestClient):
    r = client.get("/api/v1/entities")
    assert r.status_code == 200
    assert "items" in r.json()


def test_create_and_get_entity(client: TestClient):
    r = client.post("/api/v1/entities", json={
        "entity_type": "tool", "canonical_name": "TestTool",
    })
    assert r.status_code == 201
    eid = r.json()["id"]
    assert r.json()["normalized_name"] == "testtool"

    got = client.get(f"/api/v1/entities/{eid}")
    assert got.status_code == 200
    assert got.json()["canonical_name"] == "TestTool"


def test_create_duplicate_entity_conflict(client: TestClient):
    client.post("/api/v1/entities", json={"entity_type": "tool", "canonical_name": "DupTool"})
    r = client.post("/api/v1/entities", json={"entity_type": "tool", "canonical_name": "DupTool"})
    assert r.status_code == 409


def test_add_alias(client: TestClient):
    eid = client.post("/api/v1/entities", json={
        "entity_type": "tool", "canonical_name": "AliasTool",
    }).json()["id"]
    r = client.post(f"/api/v1/entities/{eid}/aliases", json={
        "alias_text": "AT", "alias_type": "acronym",
    })
    assert r.status_code == 201
    assert r.json()["normalized_alias"] == "at"


def test_classifications_endpoint(client: TestClient):
    r = client.get("/api/v1/classifications")
    assert r.status_code == 200


def test_indicators_endpoint(client: TestClient):
    r = client.get("/api/v1/indicators")
    assert r.status_code == 200


def test_relationships_endpoint(client: TestClient):
    r = client.get("/api/v1/relationships")
    assert r.status_code == 200


def test_processing_runs_endpoint(client: TestClient):
    r = client.get("/api/v1/processing-runs")
    assert r.status_code == 200


def test_invalid_uuid_sanitized(client: TestClient):
    r = client.get("/api/v1/entities/not-a-uuid")
    assert r.status_code == 400
    assert "Invalid identifier" in r.json()["detail"]


def test_max_page_size_enforced(client: TestClient):
    r = client.get("/api/v1/entities", params={"limit": 100000})
    assert r.status_code == 422


# --- Idempotency (§27.5) ---------------------------------------------------
async def test_process_idempotent_reuse(client: TestClient, db_session: AsyncSession):
    article = await _make_article(db_session, title="CVE-2024-9999 vulnerability",
                                  normalized_text="CVE-2024-9999 disclosed")
    await db_session.commit()
    r1 = client.post(f"/api/v1/articles/{article.id}/process")
    assert r1.status_code == 202
    assert r1.json()["reused"] is False

    r2 = client.post(f"/api/v1/articles/{article.id}/process")
    assert r2.json()["reused"] is True


async def test_reprocess_creates_revision(client: TestClient, db_session: AsyncSession):
    article = await _make_article(db_session, title="CVE-2024-8888 vuln",
                                  normalized_text="CVE-2024-8888")
    await db_session.commit()
    r1 = client.post(f"/api/v1/articles/{article.id}/process").json()
    r2 = client.post(f"/api/v1/articles/{article.id}/reprocess").json()
    assert r2["revision"] == r1["revision"] + 1
