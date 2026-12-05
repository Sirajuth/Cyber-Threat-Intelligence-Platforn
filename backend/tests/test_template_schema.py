"""Milestone 6 — template schema validation and lifecycle tests (§11, §12, §34)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from app.models.report_template import ReportTemplate

from app.services.reports.template_schema import (
    validate_formatting,
    validate_sections,
    validate_template_config,
)

VALID_SECTIONS = [
    {"type": "narrative", "title_key": "executive_summary"},
    {"type": "table", "title_key": "timeline", "source": "timeline"},
    {"type": "chart", "title_key": "confidence", "chart_type": "confidence"},
    {"type": "references", "title_key": "references"},
]


# -- Declarative schema: allowed config -------------------------------------

def test_valid_config_passes():
    errors = validate_template_config(VALID_SECTIONS, {"body_font": "Calibri"})
    assert errors == []


def test_unknown_renderer_component_rejected():
    errors = validate_sections([{"type": "code_exec", "title": "x"}])
    assert any("unknown renderer component" in e for e in errors)


def test_empty_sections_rejected():
    assert validate_sections([]) == ["sections: must contain at least one section"]


def test_condition_uses_allowlisted_operators():
    assert validate_sections([{"type": "narrative", "title_key": "x",
                               "condition": {"op": "exists", "field": "a"}}]) == []
    errors = validate_sections([{"type": "narrative", "title_key": "x",
                                 "condition": {"op": "eval", "field": "a"}}])
    assert any("unknown operator" in e for e in errors)


# -- Unsafe content rejection (§12) -----------------------------------------

def test_jinja_expression_rejected():
    errors = validate_sections([{"type": "narrative", "title": "{{ 7*7 }}"}])
    assert any("jinja_expression" in e for e in errors)


def test_python_eval_rejected():
    errors = validate_sections([{"type": "narrative", "title": "__import__('os')"}])
    assert any("python_code" in e for e in errors)


def test_shell_command_rejected():
    errors = validate_formatting({"header_text": "a && rm -rf /"})
    assert any("shell_meta" in e for e in errors)


def test_absolute_path_rejected():
    errors = validate_formatting({"footer_text": "see /etc/passwd for details"})
    assert any("absolute_path" in e for e in errors)


def test_network_url_rejected():
    errors = validate_sections([{"type": "narrative", "title": "fetch http://evil.example"}])
    assert any("network_call" in e for e in errors)


def test_macro_keyword_rejected():
    errors = validate_sections([{"type": "narrative", "title": "Enable VBA macro"}])
    assert any("macro_or_object" in e for e in errors)


def test_svg_asset_rejected():
    errors = validate_sections([{"type": "narrative", "title": "logo.svg here"}])
    assert any("svg_asset" in e for e in errors)


def test_disallowed_font_rejected():
    errors = validate_formatting({"body_font": "Comic Sans MS"})
    assert any("safe font allowlist" in e for e in errors)


def test_disallowed_format_key_rejected():
    errors = validate_formatting({"arbitrary_python": "import os"})
    assert any("not an allowed configuration key" in e for e in errors)


def test_bad_color_rejected():
    errors = validate_formatting({"heading_color": "not-a-color"})
    assert any("hex" in e for e in errors)


# -- Classification marking (§26) -------------------------------------------

def test_classification_marking_bounded_chars():
    assert validate_template_config(VALID_SECTIONS, None,
                                    classification_marking="INTERNAL USE ONLY") == []
    assert validate_template_config(VALID_SECTIONS, None,
                                    classification_marking="A" * 200)


# -- Lifecycle API (§11, §37) -----------------------------------------------

def _create_template(client: TestClient, report_type="weekly_cti_report") -> dict:
    resp = client.post("/api/v1/report-templates", json={
        "name": "Weekly", "report_type": report_type, "language": "en",
        "sections": VALID_SECTIONS, "approval_workflow": "review_required",
    })
    assert resp.status_code == 201
    return resp.json()


def test_validate_endpoint_reports_valid(client: TestClient):
    template = _create_template(client)
    resp = client.post(f"/api/v1/report-templates/{template['id']}/validate")
    assert resp.status_code == 200
    assert resp.json() == {"valid": True, "errors": []}


def test_create_version_increments_and_snapshots(client: TestClient):
    template = _create_template(client)
    resp = client.post(f"/api/v1/report-templates/{template['id']}/create-version", json={
        "name": "Weekly v2", "sections": VALID_SECTIONS, "change_summary": "revise",
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["version"] == 2
    assert data["template_state"] == "draft"
    # The new version is snapshotted immutably.
    versions = client.get(f"/api/v1/report-templates/{template['id']}/versions").json()
    assert versions["total"] >= 2


def test_create_version_rejects_unsafe_config(client: TestClient):
    template = _create_template(client)
    resp = client.post(f"/api/v1/report-templates/{template['id']}/create-version", json={
        "name": "Bad", "sections": [{"type": "narrative", "title": "{{ evil }}"}],
    })
    assert resp.status_code == 422


def test_activate_valid_template_succeeds(client: TestClient):
    template = _create_template(client)
    resp = client.post(f"/api/v1/report-templates/{template['id']}/activate")
    assert resp.status_code == 200
    assert resp.json()["template_state"] == "active"


async def test_activate_rejects_invalid_template(client: TestClient, db_session):
    """An unsafe template cannot be activated (§12 fail-closed)."""
    template = _create_template(client)
    # Corrupt the mutable template config directly to simulate legacy bad data.
    row = await db_session.get(ReportTemplate, __import__("uuid").UUID(template["id"]))
    row.sections = [{"type": "narrative", "title": "{{ evil }}"}]
    await db_session.commit()

    resp = client.post(f"/api/v1/report-templates/{template['id']}/activate")
    assert resp.status_code == 422


def test_retire_clears_default(client: TestClient):
    template = _create_template(client)
    client.post(f"/api/v1/report-templates/{template['id']}/set-default")
    resp = client.post(f"/api/v1/report-templates/{template['id']}/retire")
    assert resp.status_code == 200
    data = resp.json()
    assert data["template_state"] == "retired"
    assert data["is_default"] is False


def test_set_default_is_exclusive(client: TestClient):
    t1 = _create_template(client, report_type="daily_cti_brief")
    t2 = _create_template(client, report_type="daily_cti_brief")
    client.post(f"/api/v1/report-templates/{t1['id']}/set-default")
    client.post(f"/api/v1/report-templates/{t2['id']}/set-default")
    listing = client.get("/api/v1/report-templates?report_type=daily_cti_brief").json()
    defaults = [t for t in listing["items"] if t["is_default"]]
    assert len(defaults) == 1
    assert defaults[0]["id"] == t2["id"]


def test_export_returns_declarative_json(client: TestClient):
    template = _create_template(client)
    resp = client.get(f"/api/v1/report-templates/{template['id']}/export")
    assert resp.status_code == 200
    data = resp.json()
    assert data["schema_version"] == "report-template/1"
    assert "sections" in data
    # No secrets or executable expressions exported.
    assert "api_key" not in data and "script" not in data
