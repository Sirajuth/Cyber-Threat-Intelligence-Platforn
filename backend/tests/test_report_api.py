"""Milestone 6 — report generation API endpoint tests (§10).

Seeding goes through the API itself so every operation runs in the same session
the client uses (the client fixture overrides get_db with a SAVEPOINT-bound
session), matching the conventions in the existing API test modules.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

SECTIONS = [
    {"type": "narrative", "title_key": "executive_summary"},
    {"type": "narrative", "title_key": "key_findings"},
    {"type": "references", "title_key": "references"},
]


def _create_template(client: TestClient, name: str = "Daily Brief",
                     report_type: str = "daily_cti_brief",
                     workflow: str = "automatic") -> dict:
    resp = client.post("/api/v1/report-templates", json={
        "name": name, "report_type": report_type, "language": "en",
        "sections": SECTIONS, "approval_workflow": workflow,
        "description": "M6 test template",
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


def _generate(client: TestClient, template: dict, **overrides) -> dict:
    payload = {"template_id": template["id"], "report_type": template["report_type"],
               "title": "Daily Brief", "language": "en"}
    payload.update(overrides)
    resp = client.post("/api/v1/reports/generate", json=payload)
    return resp


def test_generate_returns_202(client: TestClient):
    template = _create_template(client)
    resp = _generate(client, template)
    assert resp.status_code == 202, resp.text
    data = resp.json()
    assert data["status"] == "pending"
    assert data["generation_identity"]


def test_generate_automatic_template_sets_not_required(client: TestClient):
    template = _create_template(client, workflow="automatic")
    data = _generate(client, template).json()
    assert data["approval_status"] == "not_required"


def test_generate_review_template_sets_pending_review(client: TestClient):
    template = _create_template(client, report_type="weekly_cti_report",
                                workflow="review_required")
    data = _generate(client, template).json()
    assert data["approval_status"] == "pending_review"


def test_generate_idempotent_returns_same_report(client: TestClient):
    template = _create_template(client)
    payload = {"template_id": template["id"], "report_type": template["report_type"],
               "title": "Daily Brief", "language": "en"}
    r1 = client.post("/api/v1/reports/generate", json=payload).json()
    r2 = client.post("/api/v1/reports/generate", json=payload).json()
    assert r1["id"] == r2["id"]


def test_generate_invalid_template_returns_400(client: TestClient):
    resp = client.post("/api/v1/reports/generate", json={
        "template_id": "00000000-0000-0000-0000-000000000000",
        "report_type": "daily_cti_brief", "title": "X", "language": "en",
    })
    assert resp.status_code == 400


def test_generate_refresh_without_task_returns_400(client: TestClient):
    template = _create_template(client)
    resp = _generate(client, template, refresh=True)
    assert resp.status_code == 400


def test_report_response_includes_m6_fields(client: TestClient):
    template = _create_template(client)
    data = _generate(client, template).json()
    for field in ("template_version", "publication_state", "human_document_id",
                  "classification_marking", "handling_instructions"):
        assert field in data, field
    assert data["publication_state"] == "unpublished"
    assert data["human_document_id"]


def test_template_versions_endpoint(client: TestClient):
    template = _create_template(client)
    _generate(client, template)
    resp = client.get(f"/api/v1/report-templates/{template['id']}/versions")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["total"] >= 1
    assert data["items"][0]["version"] == 1
    assert data["items"][0]["template_id"] == template["id"]


def test_template_versions_unknown_template_404(client: TestClient):
    resp = client.get("/api/v1/report-templates/00000000-0000-0000-0000-000000000000/versions")
    assert resp.status_code == 404


def test_download_not_ready_returns_409(client: TestClient):
    template = _create_template(client)
    data = _generate(client, template).json()
    resp = client.get(f"/api/v1/reports/{data['id']}/download")
    assert resp.status_code == 409


def test_preview_endpoint(client: TestClient):
    template = _create_template(client)
    data = _generate(client, template).json()
    resp = client.get(f"/api/v1/reports/{data['id']}/preview")
    assert resp.status_code == 200, resp.text
    preview = resp.json()
    assert preview["title"] == "Daily Brief"
    assert preview["publication_state"] == "unpublished"


def test_revisions_endpoint(client: TestClient):
    template = _create_template(client)
    data = _generate(client, template).json()
    resp = client.get(f"/api/v1/reports/{data['id']}/revisions")
    assert resp.status_code == 200, resp.text
    assert "total" in resp.json()


def test_generate_with_research_task_no_eligible_revision_still_creates(client: TestClient):
    """A report bound to a task without a completed research revision still
    creates (renders a template-only document); research_task_id is accepted."""
    template = _create_template(client)
    task = client.post("/api/v1/research", json={
        "research_type": "topic", "topic": "ransomware", "language": "en",
    })
    assert task.status_code == 201
    task_id = task.json()["id"]
    resp = _generate(client, template, research_task_id=task_id)
    assert resp.status_code == 202, resp.text
