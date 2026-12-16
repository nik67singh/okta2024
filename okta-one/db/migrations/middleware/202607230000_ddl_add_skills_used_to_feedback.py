"""add skills_used to feedback

Persists the names of skills that were invoked to produce the message
being rated, so feedback can be sliced by which skills were involved.

Revision ID: 202607230000
Revises: 202606150000
Create Date: 2026-07-23 16:10:09.717306
"""
from alembic import op


revision = "202607230000"
down_revision = "202606150000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE feedback "
        "ADD COLUMN IF NOT EXISTS skills_used TEXT[] NOT NULL DEFAULT '{}'"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE feedback DROP COLUMN IF EXISTS skills_used")
