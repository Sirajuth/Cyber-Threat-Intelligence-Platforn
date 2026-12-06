"""AI provider encrypted credentials (UI-managed API keys at rest)

Adds encrypted-credential storage to ``ai_provider_profiles`` so operators can
configure provider API keys through the UI and store them **encrypted at rest**
using authenticated encryption (Fernet: AES-128-CBC + HMAC-SHA256). Plaintext API
keys are never stored.

Adds:
  * credential_source        : ENCRYPTED_DATABASE (default) | ENVIRONMENT_REFERENCE
  * credential_ciphertext    : opaque authenticated-encryption token
  * encryption_key_version   : master-key version used (for future rotation)
  * credential_masked_suffix : non-sensitive masked suffix (e.g. "****abcd")
  * credential_configured    : boolean secret-configured status
  * credential_rotated_at    : last rotation timestamp

Existing rows default to ENCRYPTED_DATABASE with no credential configured;
environment-reference profiles can be migrated by an operator.

Revision ID: e3f7a9c2d814
Revises: d9e5f3a7b021
Create Date: 2026-12-05 18:00:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "e3f7a9c2d814"
down_revision: str | None = "d9e5f3a7b021"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "ai_provider_profiles",
        sa.Column("credential_source", sa.String(length=30), nullable=False,
                  server_default="encrypted_database"),
    )
    op.add_column("ai_provider_profiles",
                  sa.Column("credential_ciphertext", sa.Text(), nullable=True))
    op.add_column("ai_provider_profiles",
                  sa.Column("encryption_key_version", sa.Integer(), nullable=True))
    op.add_column("ai_provider_profiles",
                  sa.Column("credential_masked_suffix", sa.String(length=16), nullable=True))
    op.add_column("ai_provider_profiles",
                  sa.Column("credential_configured", sa.Boolean(), nullable=False,
                            server_default=sa.text("false")))
    op.add_column("ai_provider_profiles",
                  sa.Column("credential_rotated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_ai_provider_cred_source", "ai_provider_profiles", ["credential_source"])


def downgrade() -> None:
    op.drop_index("ix_ai_provider_cred_source", table_name="ai_provider_profiles")
    op.drop_column("ai_provider_profiles", "credential_rotated_at")
    op.drop_column("ai_provider_profiles", "credential_configured")
    op.drop_column("ai_provider_profiles", "credential_masked_suffix")
    op.drop_column("ai_provider_profiles", "encryption_key_version")
    op.drop_column("ai_provider_profiles", "credential_ciphertext")
    op.drop_column("ai_provider_profiles", "credential_source")
