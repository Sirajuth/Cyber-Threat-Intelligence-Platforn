"""seed default report templates

Creates the default report templates with the approval workflows defined in
PROMPT.md section 5. These are defaults, not hardcoded restrictions.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-05 04:35:00.000000

"""
from __future__ import annotations

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels: str | None = None
depends_on: str | None = None


# (report_type, name, approval_workflow)
DEFAULT_TEMPLATES = [
    ("daily_brief", "Daily Cyber Threat Intelligence Brief", "automatic"),
    ("internal_research_note", "Internal Research Note", "automatic"),
    ("weekly_cti_report", "Weekly Cyber Threat Intelligence Report", "review_required"),
    ("master_cti_report", "Master Cyber Threat Intelligence Report", "review_required"),
    ("malware_analysis", "Malware Analysis Report", "review_required"),
    ("apt_intelligence", "APT Intelligence Report", "review_required"),
    ("threat_actor_profile", "Threat Actor Profile", "review_required"),
    ("campaign_analysis", "Cyber Campaign Analysis", "review_required"),
    ("incident_report", "Cybersecurity Incident Report", "review_required"),
    ("security_advisory", "Security Advisory Report", "review_required"),
    ("vulnerability_intelligence", "Vulnerability Intelligence Report", "review_required"),
    ("ai_threat_research", "AI-Driven Cyber Threat Research", "review_required"),
]

DEFAULT_SECTIONS = [
    {"title": "Executive Summary", "type": "narrative"},
    {"title": "Key Findings", "type": "narrative"},
    {"title": "Detailed Analysis", "type": "narrative"},
    {"title": "Sources and References", "type": "references"},
]


def upgrade() -> None:
    templates = sa.table(
        "report_templates",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("report_type", sa.String),
        sa.column("language", sa.String),
        sa.column("version", sa.Integer),
        sa.column("sections", postgresql.JSONB),
        sa.column("is_default", sa.Boolean),
        sa.column("is_active", sa.Boolean),
        sa.column("approval_workflow", sa.String),
        sa.column("description", sa.Text),
    )
    rows = [
        {
            "id": uuid.uuid4(),
            "name": name,
            "report_type": report_type,
            "language": "en",
            "version": 1,
            "sections": DEFAULT_SECTIONS,
            "is_default": True,
            "is_active": True,
            "approval_workflow": workflow,
            "description": f"Default template for {name}.",
        }
        for report_type, name, workflow in DEFAULT_TEMPLATES
    ]
    op.bulk_insert(templates, rows)


def downgrade() -> None:
    op.execute("DELETE FROM report_templates WHERE is_default = true AND version = 1")
