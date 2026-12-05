"""Report template and approval workflow tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.fingerprint import report_generation_fingerprint


def _template_payload(**overrides):
    base = {
        "name": "Weekly CTI Report",
        "report_type": "weekly_cti_report",
        "language": "en",
        "sections": [{"title": "Executive Summary", "type": "narrative"}],
        "approval_workflow": "review_required",
    }
    base.update(overrides)
    return base


def test_create_template(client: TestClient):
    r = client.post("/api/v1/report-templates", json=_template_payload())
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Weekly CTI Report"
    assert data["approval_workflow"] == "review_required"
    assert data["version"] == 1


def test_default_template_exclusivity(client: TestClient):
    client.post("/api/v1/report-templates", json=_template_payload(name="T1", is_default=True))
    client.post("/api/v1/report-templates", json=_template_payload(name="T2", is_default=True))
    list_r = client.get("/api/v1/report-templates?report_type=weekly_cti_report")
    items = list_r.json()["items"]
    defaults = [t for t in items if t["is_default"]]
    # Only one default per type+language.
    assert len(defaults) == 1


def test_report_creation_respects_approval_workflow(client: TestClient):
    template = client.post("/api/v1/report-templates", json=_template_payload()).json()
    report = client.post("/api/v1/reports", json={
        "template_id": template["id"],
        "report_type": "weekly_cti_report",
        "title": "Weekly Report - December 2026",
        "language": "en",
    })
    assert report.status_code == 201
    data = report.json()
    assert data["approval_status"] == "pending_review"
    assert data["status"] == "pending"


def test_report_approval_flow(client: TestClient):
    template = client.post("/api/v1/report-templates", json=_template_payload()).json()
    report = client.post("/api/v1/reports", json={
        "template_id": template["id"],
        "report_type": "weekly_cti_report",
        "title": "Report for approval",
    }).json()

    approved = client.post(f"/api/v1/reports/{report['id']}/approval", json={
        "action": "approve",
        "reviewer": "analyst@example.com",
        "notes": "Looks good",
    })

    assert approved.status_code == 200
    data = approved.json()
    assert data["approval_status"] == "approved"
    assert data["reviewed_by"] == "analyst@example.com"


def test_report_generation_fingerprint_deterministic():
    fp1 = report_generation_fingerprint(
        research_task_id="task-1", research_revision=1, report_type="daily",
        language="en", template_id="tpl-1", template_version=1, document_revision=1,
    )
    fp2 = report_generation_fingerprint(
        research_task_id="task-1", research_revision=1, report_type="daily",
        language="en", template_id="tpl-1", template_version=1, document_revision=1,
    )
    assert fp1 == fp2
