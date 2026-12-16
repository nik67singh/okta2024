"""add run_id to feedback

Persists a run identifier for the turn that produced the message being
rated (currently piggybacks on message_id, which already uniquely
identifies the turn). A distinct trace/run id can be wired in later if
needed.

Revision ID: 202608100000
Revises: 202607240001
Create Date: 2026-08-10
"""
from alembic import op


revision = "202608100000"
down_revision = "202607240001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE feedback ADD COLUMN IF NOT EXISTS run_id TEXT")


def downgrade() -> None:
    op.execute("ALTER TABLE feedback DROP COLUMN IF EXISTS run_id")
