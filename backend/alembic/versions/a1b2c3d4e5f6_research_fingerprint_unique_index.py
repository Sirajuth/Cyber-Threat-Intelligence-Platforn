"""add unique index on research fingerprint

Revision ID: a1b2c3d4e5f6
Revises: 414d91d2d45a
Create Date: 2026-12-05 04:30:00.000000

"""
from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "414d91d2d45a"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_index(
        "ix_research_fingerprint_unique",
        "research_tasks",
        ["research_fingerprint"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_research_fingerprint_unique", table_name="research_tasks")
