"""Advisory and vulnerability API tests (§27.8)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_vulnerabilities_list_empty(client: TestClient):
    r = client.get("/api/v1/vulnerabilities")
    assert r.status_code == 200
    body = r.json()
    assert "items" in body and "total" in body


def test_vulnerability_by_cve_not_found(client: TestClient):
    r = client.get("/api/v1/vulnerabilities/by-cve/CVE-2099-0001")
    assert r.status_code == 404


def test_advisories_list_empty(client: TestClient):
    r = client.get("/api/v1/advisories")
    assert r.status_code == 200
    assert "items" in r.json()


def test_manual_advisory_entry_creates(client: TestClient):
    r = client.post("/api/v1/advisories/manual-entry", json={
        "publisher": "Acme", "advisory_id": "SA25-001", "title": "Acme advisory",
        "cve_ids": ["CVE-2024-1234"],
    })
    assert r.status_code == 201
    body = r.json()
    aid = body["id"]
    assert body["publisher"] == "Acme"

    # Version history created.
    versions = client.get(f"/api/v1/advisories/{aid}/versions")
    assert versions.status_code == 200
    assert versions.json()["total"] >= 1

    # Linked vulnerability visible.
    vulns = client.get(f"/api/v1/vulnerabilities/by-cve/CVE-2024-1234")
    assert vulns.status_code == 200


def test_manual_advisory_duplicate_conflict(client: TestClient):
    payload = {"publisher": "Dup", "advisory_id": "DUP-1", "title": "dup"}
    r1 = client.post("/api/v1/advisories/manual-entry", json=payload)
    r2 = client.post("/api/v1/advisories/manual-entry", json=payload)
    assert r1.status_code == 201
    assert r2.status_code == 409


def test_advisory_confirm_reject(client: TestClient):
    aid = client.post("/api/v1/advisories/manual-entry", json={
        "publisher": "Rev", "advisory_id": "REV-1", "title": "review me"}).json()["id"]
    assert client.post(f"/api/v1/advisories/{aid}/confirm").json()["review_state"] == "confirmed"
    assert client.post(f"/api/v1/advisories/{aid}/reject").json()["review_state"] == "rejected"


def test_nvd_sync_requires_bounded_window(client: TestClient):
    r = client.post("/api/v1/advisory-sync/nvd", json={
        "start": "2024-01-01T00:00:00Z", "end": "2024-01-02T00:00:00Z"})
    assert r.status_code == 202


def test_nvd_sync_rejects_inverted_window(client: TestClient):
    r = client.post("/api/v1/advisory-sync/nvd", json={
        "start": "2024-01-02T00:00:00Z", "end": "2024-01-01T00:00:00Z"})
    assert r.status_code == 422


def test_nvd_sync_rejects_oversized_window(client: TestClient):
    r = client.post("/api/v1/advisory-sync/nvd", json={
        "start": "2020-01-01T00:00:00Z", "end": "2024-01-01T00:00:00Z"})
    assert r.status_code == 422


def test_kev_sync_trigger(client: TestClient):
    r = client.post("/api/v1/advisory-sync/cisa-kev")
    assert r.status_code == 202
    assert "run_id" in r.json()


def test_sync_runs_list(client: TestClient):
    r = client.get("/api/v1/advisory-sync/runs")
    assert r.status_code == 200


def test_invalid_uuid_sanitized(client: TestClient):
    r = client.get("/api/v1/vulnerabilities/not-a-uuid")
    assert r.status_code == 400


def test_invalid_sort_rejected(client: TestClient):
    r = client.get("/api/v1/vulnerabilities", params={"sort": "DROP TABLE;--"})
    assert r.status_code == 422


def test_oversized_page_rejected(client: TestClient):
    r = client.get("/api/v1/vulnerabilities", params={"limit": 100000})
    assert r.status_code == 422
