"""milestone6 retire superseded legacy default templates (§7, §11, §13)

The Foundation seed used a first-generation set of report-type slugs. Milestone 6
introduced the canonical report-type registry with refined slugs. Both families
ended up flagged as default for English, so two templates competed as "the daily
brief". This migration reconciles by SOFT-RETIRING (never deleting) the
superseded legacy defaults: is_default -> false, template_state -> 'retired'.

Idempotent: re-running leaves already-retired rows untouched. No data is lost;
every row remains and any report referencing a legacy template is unaffected
(the reports FK is RESTRICT and this only flips flags).

Revision ID: d9e5f3a7b021
Revises: c8d4e2f6a910
Create Date: 2026-12-05 16:05:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "d9e5f3a7b021"
down_revision: str | None = "c8d4e2f6a910"
branch_labels: str | None = None
depends_on: str | None = None

# Legacy Foundation slugs superseded by the canonical Milestone 6 registry slug
# for the same report type.
_SUPERSEDED_SLUGS = (
    "daily_brief",               # -> daily_cti_brief
    "campaign_analysis",         # -> cyber_campaign_analysis
    "security_advisory",         # -> security_advisory_report
    "vulnerability_intelligence",  # -> vulnerability_intelligence_report
    "ai_threat_research",        # -> ai_driven_threat_research
    "incident_report",           # -> cybersecurity_incident_report
)


def upgrade() -> None:
    bind = op.get_bind()
    placeholders = ", ".join(f":slug_{i}" for i in range(len(_SUPERSEDED_SLUGS)))
    params = {f"slug_{i}": slug for i, slug in enumerate(_SUPERSEDED_SLUGS)}
    # Soft-retire only superseded LEGACY defaults; keep canonical M6 defaults.
    bind.execute(
        sa.text(
            f"""
            UPDATE report_templates
            SET is_default = false, template_state = 'retired'
            WHERE report_type IN ({placeholders})
              AND is_default = true
            """
        ),
        params,
    )


def downgrade() -> None:
    bind = op.get_bind()
    placeholders = ", ".join(f":slug_{i}" for i in range(len(_SUPERSEDED_SLUGS)))
    params = {f"slug_{i}": slug for i, slug in enumerate(_SUPERSEDED_SLUGS)}
    bind.execute(
        sa.text(
            f"""
            UPDATE report_templates
            SET is_default = true, template_state = 'active'
            WHERE report_type IN ({placeholders})
              AND template_state = 'retired'
            """
        ),
        params,
    )
