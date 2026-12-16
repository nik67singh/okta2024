"""add channel to feedback

Distinguishes web vs Slack-originated feedback rows, so downstream
consumers (fetch-negative-feedback-logs, Studio's observability tab) can
filter/report per surface. Defaults to 'web' so every pre-existing row
backfills correctly with no separate UPDATE statement.

Revision ID: 202610010000
Revises: 202609150000
Create Date: 2026-10-01
"""
from alembic import op


revision = "202610010000"
down_revision = "202609150000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE feedback ADD COLUMN IF NOT EXISTS channel TEXT NOT NULL DEFAULT 'web'"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_feedback_channel ON feedback (channel)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_feedback_channel")
    op.execute("ALTER TABLE feedback DROP COLUMN IF EXISTS channel")
