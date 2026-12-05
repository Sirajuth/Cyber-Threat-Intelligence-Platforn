"""milestone6 report templates and docx generation

Revision ID: f7a3c91d2b44
Revises: e9572f27386b
Create Date: 2026-12-05 15:20:00.000000

Adds immutable report-template versions, report document revisions, and
additive report/generation-attempt columns for deterministic, traceable DOCX
generation (Milestone 6 §4, §9, §10).
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "f7a3c91d2b44"
down_revision: str | None = "e9572f27386b"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Immutable report-template version history (§9).
    op.create_table(
        "report_template_versions",
        sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("sections", postgresql.JSONB(), nullable=False),
        sa.Column("formatting", postgresql.JSONB(), nullable=True),
        sa.Column("approval_workflow", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("change_summary", sa.Text(), nullable=True),
        sa.Column("template_state", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["template_id"], ["report_templates.id"], ondelete="CASCADE",
            name=op.f("fk_report_template_versions_template_id_report_templates"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_template_versions")),
    )
    op.create_index(
        "ix_template_version_unique", "report_template_versions",
        ["template_id", "version"], unique=True,
    )

    # Immutable generated-document revisions (§9).
    op.create_table(
        "report_document_revisions",
        sa.Column("report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("generation_identity", sa.String(length=64), nullable=False),
        sa.Column("research_revision_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("template_version", sa.Integer(), nullable=False),
        sa.Column("renderer_version", sa.String(length=40), nullable=False),
        sa.Column("report_type", sa.String(length=100), nullable=False),
        sa.Column("language", sa.String(length=10), nullable=False),
        sa.Column("document_revision", sa.Integer(), nullable=False),
        sa.Column("input_snapshot_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("output_checksum", sa.String(length=64), nullable=True),
        sa.Column("storage_path", sa.Text(), nullable=True),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column("mime_type", sa.String(length=100), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("page_count_estimate", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("validation", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("validation_detail", postgresql.JSONB(), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("provider_metadata", postgresql.JSONB(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["report_id"], ["reports.id"], ondelete="CASCADE",
            name=op.f("fk_report_document_revisions_report_id_reports"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_document_revisions")),
    )
    op.create_index(
        "ix_report_doc_rev_report_rev", "report_document_revisions",
        ["report_id", "revision"], unique=True,
    )
    op.create_index(
        "ix_report_doc_rev_identity", "report_document_revisions",
        ["generation_identity"], unique=True,
    )
    op.create_index(
        "ix_report_doc_rev_status", "report_document_revisions", ["status"],
    )

    # Additive report columns (§9).
    op.add_column("reports", sa.Column(
        "template_version_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("reports", sa.Column(
        "template_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("reports", sa.Column(
        "classification_marking", sa.String(length=100), nullable=True))
    op.add_column("reports", sa.Column(
        "handling_instructions", sa.Text(), nullable=True))
    op.add_column("reports", sa.Column(
        "publication_state", sa.String(length=30), nullable=False, server_default="unpublished"))
    op.add_column("reports", sa.Column(
        "generation_identity", sa.String(length=64), nullable=True))
    op.add_column("reports", sa.Column(
        "human_document_id", sa.String(length=64), nullable=True))
    op.create_index(
        "ix_report_generation_identity", "reports", ["generation_identity"],
        unique=True, postgresql_where=sa.text("generation_identity IS NOT NULL"),
    )
    op.create_index(
        "ix_report_publication_state", "reports", ["publication_state"],
    )

    # Additive generation-attempt columns (§9, §10).
    op.add_column("generation_attempts", sa.Column(
        "renderer_version", sa.String(length=40), nullable=True))
    op.add_column("generation_attempts", sa.Column(
        "error_code", sa.String(length=100), nullable=True))
    op.add_column("generation_attempts", sa.Column(
        "document_revision_id", postgresql.UUID(as_uuid=True), nullable=True))


def downgrade() -> None:
    op.drop_column("generation_attempts", "document_revision_id")
    op.drop_column("generation_attempts", "error_code")
    op.drop_column("generation_attempts", "renderer_version")

    op.drop_index("ix_report_publication_state", table_name="reports")
    op.drop_index("ix_report_generation_identity", table_name="reports")
    op.drop_column("reports", "human_document_id")
    op.drop_column("reports", "generation_identity")
    op.drop_column("reports", "publication_state")
    op.drop_column("reports", "handling_instructions")
    op.drop_column("reports", "classification_marking")
    op.drop_column("reports", "template_version")
    op.drop_column("reports", "template_version_id")

    op.drop_index("ix_report_doc_rev_status", table_name="report_document_revisions")
    op.drop_index("ix_report_doc_rev_identity", table_name="report_document_revisions")
    op.drop_index("ix_report_doc_rev_report_rev", table_name="report_document_revisions")
    op.drop_table("report_document_revisions")

    op.drop_index("ix_template_version_unique", table_name="report_template_versions")
    op.drop_table("report_template_versions")
