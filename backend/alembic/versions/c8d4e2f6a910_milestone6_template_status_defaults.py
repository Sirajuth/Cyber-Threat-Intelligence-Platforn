"""milestone6 template status and default-template uniqueness (§11, §13)

Adds a template lifecycle status column and a database-enforced uniqueness
constraint guaranteeing at most one default active template per
(report_type, language). Also seeds conservative default templates for English
and Indonesian deterministically and idempotently.

Revision ID: c8d4e2f6a910
Revises: f7a3c91d2b44
Create Date: 2026-12-05 15:45:00.000000
"""
from __future__ import annotations

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c8d4e2f6a910"
down_revision: str | None = "f7a3c91d2b44"
branch_labels: str | None = None
depends_on: str | None = None


# (report_type, name_en, approval_workflow)
_DEFAULT_TEMPLATES_EN = [
    ("daily_cti_brief", "Daily Cyber Threat Intelligence Brief", "automatic"),
    ("internal_research_note", "Internal Research Note", "automatic"),
    ("weekly_cti_report", "Weekly Cyber Threat Intelligence Report", "review_required"),
    ("master_cti_report", "Master Cyber Threat Intelligence Report", "review_required"),
    ("malware_analysis", "Malware Analysis Report", "review_required"),
    ("apt_intelligence", "APT Intelligence Report", "review_required"),
    ("threat_actor_profile", "Threat Actor Profile", "review_required"),
    ("cyber_campaign_analysis", "Cyber Campaign Analysis", "review_required"),
    ("cybersecurity_incident_report", "Cybersecurity Incident Report", "review_required"),
    ("security_advisory_report", "Security Advisory Report", "review_required"),
    ("vulnerability_intelligence_report", "Vulnerability Intelligence Report", "review_required"),
    ("ai_driven_threat_research", "AI-Driven Cyber Threat Research", "review_required"),
]

_DEFAULT_TEMPLATES_ID = [
    ("daily_cti_brief", "Ringkasan Singkat Intelijen Siber Harian", "automatic"),
    ("internal_research_note", "Catatan Riset Internal", "automatic"),
    ("weekly_cti_report", "Laporan Intelijen Siber Mingguan", "review_required"),
    ("master_cti_report", "Laporan Induk Intelijen Siber", "review_required"),
    ("malware_analysis", "Laporan Analisis Malware", "review_required"),
    ("apt_intelligence", "Laporan Intelijen APT", "review_required"),
    ("threat_actor_profile", "Profil Aktor Ancaman", "review_required"),
    ("cyber_campaign_analysis", "Analisis Kampanye Siber", "review_required"),
    ("cybersecurity_incident_report", "Laporan Insiden Keamanan Siber", "review_required"),
    ("security_advisory_report", "Laporan Artikel Keamanan", "review_required"),
    ("vulnerability_intelligence_report", "Laporan Intelijen Kerentanan", "review_required"),
    ("ai_driven_threat_research", "Riset Ancaman Siber Berbasis AI", "review_required"),
]

# Reusable common section plan (referenced, not duplicated per type).
_CORE_SECTIONS = [
    {"type": "narrative", "title_key": "executive_summary"},
    {"type": "narrative", "title_key": "key_findings"},
    {"type": "narrative", "title_key": "detailed_analysis"},
    {"type": "table", "title_key": "timeline", "source": "timeline"},
    {"type": "table", "title_key": "entities", "source": "entities"},
    {"type": "table", "title_key": "vulnerabilities", "source": "vulnerabilities"},
    {"type": "narrative", "title_key": "analytical_assessments"},
    {"type": "narrative", "title_key": "recommended_considerations"},
    {"type": "table", "title_key": "contradictions", "source": "contradictions"},
    {"type": "table", "title_key": "information_gaps", "source": "information_gaps"},
    {"type": "narrative", "title_key": "source_coverage"},
    {"type": "references", "title_key": "references"},
]

_BRIEF_SECTIONS = [
    {"type": "narrative", "title_key": "executive_summary"},
    {"type": "narrative", "title_key": "key_findings"},
    {"type": "table", "title_key": "timeline", "source": "timeline"},
    {"type": "narrative", "title_key": "source_coverage"},
    {"type": "references", "title_key": "references"},
]

_DEFAULT_FORMATTING = {
    "body_font": "Calibri",
    "body_size_pt": 11,
    "heading_font": "Calibri",
    "heading_color": "1F3864",
    "cover_page": True,
    "table_of_contents": True,
    "page_numbers": True,
    "citation_style": "numbered",
    "margins_cm": {"top": 2.2, "bottom": 2.2, "left": 2.5, "right": 2.5},
}


def _sections_for(report_type: str) -> list[dict]:
    return [dict(s) for s in (
        _BRIEF_SECTIONS if report_type == "daily_cti_brief" else _CORE_SECTIONS
    )]


def upgrade() -> None:
    # Lifecycle status (§11): DRAFT / ACTIVE / RETIRED / INVALID.
    op.add_column("report_templates", sa.Column(
        "template_state", sa.String(length=30), nullable=False, server_default="active"))

    # Reconcile any pre-existing duplicate defaults so the new unique partial
    # index can be created safely (keep the oldest default per type+language).
    op.execute("""
        UPDATE report_templates SET is_default = false
        WHERE is_default = true
          AND id NOT IN (
            SELECT DISTINCT ON (report_type, language) id
            FROM report_templates
            WHERE is_default = true
            ORDER BY report_type, language, created_at ASC
          )
    """)

    # At most one default template per (report_type, language) — database-enforced (§11).
    op.create_index(
        "uq_template_default_per_type_lang", "report_templates",
        ["report_type", "language"], unique=True,
        postgresql_where=sa.text("is_default = true"),
    )

    _seed_defaults()


def _seed_defaults() -> None:
    """Seed en+id default templates deterministically and idempotently (§13)."""
    templates = sa.table(
        "report_templates",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("report_type", sa.String),
        sa.column("language", sa.String),
        sa.column("version", sa.Integer),
        sa.column("sections", postgresql.JSONB),
        sa.column("formatting", postgresql.JSONB),
        sa.column("is_default", sa.Boolean),
        sa.column("is_active", sa.Boolean),
        sa.column("approval_workflow", sa.String),
        sa.column("description", sa.Text),
        sa.column("template_state", sa.String),
    )

    rows = []
    for report_type, name, workflow in _DEFAULT_TEMPLATES_EN:
        rows.append({
            "id": uuid.uuid4(), "name": name, "report_type": report_type,
            "language": "en", "version": 1,
            "sections": _sections_for(report_type), "formatting": _DEFAULT_FORMATTING,
            "is_default": True, "is_active": True, "approval_workflow": workflow,
            "description": f"Default template for {name} (en).",
            "template_state": "active",
        })
    for report_type, name, workflow in _DEFAULT_TEMPLATES_ID:
        rows.append({
            "id": uuid.uuid4(), "name": name, "report_type": report_type,
            "language": "id", "version": 1,
            "sections": _sections_for(report_type), "formatting": _DEFAULT_FORMATTING,
            "is_default": True, "is_active": True, "approval_workflow": workflow,
            "description": f"Templat bawaan untuk {name} (id).",
            "template_state": "active",
        })

    # Idempotent: only insert (report_type, language) pairs that do not exist yet.
    bind = op.get_bind()
    existing = bind.execute(sa.text(
        "SELECT report_type, language FROM report_templates WHERE is_default = true"
    )).fetchall()
    existing_pairs = {(r[0], r[1]) for r in existing}
    to_insert = [r for r in rows if (r["report_type"], r["language"]) not in existing_pairs]
    if to_insert:
        op.bulk_insert(templates, to_insert)


def downgrade() -> None:
    op.drop_index("uq_template_default_per_type_lang", table_name="report_templates")
    op.drop_column("report_templates", "template_state")
