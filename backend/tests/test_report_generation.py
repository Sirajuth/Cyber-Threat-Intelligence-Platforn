"""Milestone 6 — report templates and DOCX generation tests.

Covers: label + report-type registries, content builder, the deterministic DOCX
renderer (valid, structured, localized), generation-identity idempotency, and the
generation orchestrator (request -> outbox event, render -> document revision).
API endpoint tests live in test_report_api.py.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import replace

import pytest

from app.models.enums import ReportStatus
from app.services.reports import labels as L
from app.services.reports.content import (
    build_blocks,
    build_document_context,
    input_snapshot_fingerprint,
)
from app.services.reports.generator import (
    GenerationRequest,
    render_report,
    request_report_generation,
)
from app.services.reports.registry import (
    REPORT_TYPES,
    default_approval_status,
)
from app.services.reports.renderer import (
    RENDERER_VERSION,
    estimate_page_count,
    render_report_docx,
    validate_docx,
)
from app.services.fingerprint import report_generation_identity
from sqlalchemy import select
from app.models.outbox_event import OutboxEvent
from app.models.report import Report
from app.models.report_document_revision import ReportDocumentRevision
from app.models.report_template import ReportTemplate


SAMPLE_SYNTHESIS = {
    "executive_overview": {"text": "Ransomware activity rose in Q4.", "citation_keys": []},
    "key_findings": [
        {"finding_id": "FND-001", "title": "LockBit active",
         "text": "LockBit exploited CVE-2024-12345.", "confidence": "HIGH",
         "citation_keys": ["CIT-001"]},
    ],
    "timeline": [{"occurred_at": "2026-01-01", "description": "Initial intrusion",
                  "confidence": "MEDIUM"}],
    "entities": [{"observed_name": "LockBit", "entity_type": "malware", "role": "primary"}],
    "vulnerabilities": [{"canonical_identifier": "CVE-2024-12345",
                         "description": "RCE", "confidence": "HIGH"}],
    "contradictions": [],
    "information_gaps": [{"description": "Initial access unknown",
                          "importance": "HIGH", "status": "OPEN"}],
    "analytical_assessments": [{"assessment_id": "ASM-001",
                                "text": "Likely financially motivated",
                                "confidence": "MEDIUM"}],
    "recommended_considerations": [{"consideration_id": "REC-001",
                                    "text": "Patch ACME immediately"}],
    "source_coverage": {"eligible_evidence_count": 3, "selected_evidence_count": 3,
                        "independent_publishers": 2, "authoritative_sources": 1,
                        "limitations": ["English sources only"]},
}

SAMPLE_EVIDENCE = [
    {"citation_key": "CIT-001", "title": "LockBit spike", "publisher": "Vendor X",
     "source_url": "https://example.com/x", "published_at": None,
     "reliability_tier": "authoritative"},
]

SECTIONS = [
    {"type": "narrative", "title_key": "executive_summary"},
    {"type": "narrative", "title_key": "key_findings"},
    {"type": "table", "title_key": "timeline", "source": "timeline"},
    {"type": "table", "title_key": "vulnerabilities", "source": "vulnerabilities"},
    {"type": "narrative", "title_key": "analytical_assessments"},
    {"type": "narrative", "title_key": "recommended_considerations"},
    {"type": "narrative", "title_key": "source_coverage"},
    {"type": "references", "title_key": "references"},
]


def _context(language: str = "en"):
    return build_document_context(
        title="Q4 Ransomware", report_type="weekly_cti_report",
        report_type_name=L.report_type_name("weekly_cti_report", language),
        language=language, sections=SECTIONS, synthesis=SAMPLE_SYNTHESIS,
        evidence=SAMPLE_EVIDENCE, classification_marking="INTERNAL USE ONLY",
        handling_instructions="Do not distribute.", document_revision=1,
    )


# -- Registry + labels ------------------------------------------------------

def test_report_type_registry_has_all_twelve_types():
    assert len(REPORT_TYPES) == 12


def test_default_approval_policy_matches_spec():
    assert default_approval_status("daily_cti_brief") == "not_required"
    assert default_approval_status("internal_research_note") == "not_required"
    assert default_approval_status("weekly_cti_report") == "pending_review"
    assert default_approval_status("master_cti_report") == "pending_review"


def test_labels_localize_en_and_id():
    assert L.label("table_of_contents", "en") == "Table of Contents"
    assert L.label("table_of_contents", "id") == "Daftar Isi"
    assert L.report_type_name("daily_cti_brief", "id") != \
        L.report_type_name("daily_cti_brief", "en")


# -- Content builder --------------------------------------------------------

def test_content_builder_blocks_and_references():
    ctx = _context()
    blocks = build_blocks(ctx)
    kinds = [b["kind"] for b in blocks]
    assert "references" in kinds and "table" in kinds and "narrative" in kinds
    refs_block = next(b for b in blocks if b["kind"] == "references")
    assert refs_block["references"][0]["citation_key"] == "CIT-001"


def test_content_builder_empty_section_is_explicit():
    syn = dict(SAMPLE_SYNTHESIS)
    syn["key_findings"] = []
    ctx = build_document_context(
        title="T", report_type="weekly_cti_report", report_type_name="Weekly",
        language="en", sections=[{"type": "narrative", "title_key": "key_findings"}],
        synthesis=syn, evidence=SAMPLE_EVIDENCE,
        classification_marking="X", handling_instructions="Y",
    )
    blocks = build_blocks(ctx)
    assert blocks[0]["content"][0]["kind"] == "empty"


def test_input_snapshot_fingerprint_changes_with_content():
    a = input_snapshot_fingerprint(SAMPLE_SYNTHESIS, SAMPLE_EVIDENCE, {})
    b = input_snapshot_fingerprint(SAMPLE_SYNTHESIS, SAMPLE_EVIDENCE, {})
    syn2 = dict(SAMPLE_SYNTHESIS)
    syn2["key_findings"] = []
    c = input_snapshot_fingerprint(syn2, SAMPLE_EVIDENCE, {})
    assert a == b and a != c


# -- Renderer ---------------------------------------------------------------

def test_renderer_produces_valid_docx():
    data, version = render_report_docx(_context())
    assert version == RENDERER_VERSION
    assert data[:2] == b"PK"
    result = validate_docx(data)
    assert result["valid"] is True
    assert result["file_size"] == len(data)


def test_renderer_document_is_structured_not_a_text_block():
    data, _ = render_report_docx(_context())
    z = zipfile.ZipFile(io.BytesIO(data))
    assert "word/document.xml" in z.namelist()
    assert len(z.namelist()) > 5
    assert estimate_page_count(data) >= 1


def test_renderer_localizes_indonesian():
    _, _ = render_report_docx(_context("en"))
    data_id, _ = render_report_docx(_context("id"))
    assert validate_docx(data_id)["valid"]


def test_renderer_validation_rejects_garbage():
    assert validate_docx(b"not a docx file at all")["valid"] is False


# -- Generation identity ----------------------------------------------------

def _identity(**overrides):
    base = dict(
        research_task_id="task", research_revision_id="rev", report_type="weekly",
        language="en", template_id="tpl", template_version=1,
        renderer_version=RENDERER_VERSION, document_revision=1,
        config_snapshot={"a": 1}, regeneration_counter=0,
    )
    base.update(overrides)
    return report_generation_identity(**base)


def test_generation_identity_deterministic():
    assert _identity() == _identity()


def test_generation_identity_changes_on_template_version():
    assert _identity(template_version=1) != _identity(template_version=2)


def test_generation_identity_changes_on_research_revision():
    assert _identity(research_revision_id="r1") != _identity(research_revision_id="r2")


def test_generation_identity_changes_on_regeneration():
    assert _identity(regeneration_counter=0) != _identity(regeneration_counter=1)


# -- Orchestrator: request -> outbox ---------------------------------------

async def _seed_template(session) -> ReportTemplate:
    template = ReportTemplate(
        name="Weekly CTI", report_type="weekly_cti_report", language="en",
        version=1, sections=SECTIONS, formatting=None, is_default=False,
        is_active=True, approval_workflow="review_required", description="test",
    )
    session.add(template)
    await session.flush()
    return template


async def test_request_generation_creates_report_and_outbox(db_session):
    template = await _seed_template(db_session)
    result = await request_report_generation(
        db_session,
        GenerationRequest(research_task_id=None, template_id=str(template.id),
                          report_type="weekly_cti_report", title="Weekly",
                          language="en"),
    )
    assert result["created"] is True
    assert result["status"] == "pending"

    events = (await db_session.execute(
        select(OutboxEvent).where(OutboxEvent.event_type == "report.generate")
    )).scalars().all()
    assert len(events) == 1
    assert events[0].payload["report_id"] == result["report_id"]


async def test_request_generation_is_idempotent(db_session):
    template = await _seed_template(db_session)
    req = GenerationRequest(research_task_id=None, template_id=str(template.id),
                            report_type="weekly_cti_report", title="Weekly",
                            language="en")
    first = await request_report_generation(db_session, req)
    second = await request_report_generation(db_session, req)
    assert second["created"] is False
    assert second["reused"] is True
    assert second["report_id"] == first["report_id"]


async def test_refresh_creates_new_document_revision(db_session):
    template = await _seed_template(db_session)
    req = GenerationRequest(research_task_id=None, template_id=str(template.id),
                            report_type="weekly_cti_report", title="Weekly",
                            language="en")
    first = await request_report_generation(db_session, req)
    refreshed = await request_report_generation(db_session, replace(req, refresh=True))
    assert refreshed["created"] is True
    assert refreshed["generation_identity"] != first["generation_identity"]


async def test_render_produces_completed_document_revision(db_session, monkeypatch, tmp_path):
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path))
    from app.services.file_storage import FileStorage
    monkeypatch.setattr(FileStorage, "__init__",
                        lambda self, root=None: setattr(self, "_root", tmp_path))
    template = await _seed_template(db_session)
    result = await request_report_generation(
        db_session,
        GenerationRequest(research_task_id=None, template_id=str(template.id),
                          report_type="weekly_cti_report", title="Weekly",
                          language="en"),
    )
    out = await render_report(db_session, report_id=result["report_id"])
    assert out["status"] == "completed"
    assert out["validation"]["valid"] is True

    revision = (await db_session.execute(
        select(ReportDocumentRevision)
        .where(ReportDocumentRevision.report_id == __import__("uuid").UUID(result["report_id"]))
    )).scalars().one()
    assert revision.output_checksum
    assert revision.mime_type.endswith("wordprocessingml.document")
    assert revision.renderer_version == RENDERER_VERSION

    report = await db_session.get(Report, __import__("uuid").UUID(result["report_id"]))
    assert report.status == ReportStatus.COMPLETED
    # Re-render is idempotent (reuses completed revision).
    again = await render_report(db_session, report_id=result["report_id"])
    assert again["reused"] is True
