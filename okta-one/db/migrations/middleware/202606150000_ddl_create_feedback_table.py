"""create feedback table

Persists user thumbs-up/down on agent messages. Keyed on
(thread_id, message_id) so re-submits are upserts, not duplicates.

Data classification: Okta Restricted — Okta Data Classification and Handling
Standard. Rows store the full question/answer conversation text alongside
user_id/user_email, so they contain personal information and must be
classified consistently with the conversation content they capture (which is
itself Restricted). This table is Restricted, not Internal.

First migration in the middleware chain. Run via
`alembic --name middleware upgrade head`. The chain targets the
middleware logical DB (separate from agent), so its alembic_version
table sits inside that DB and stays isolated from the agent chain's.

Revision ID: 202606150000
Revises:
Create Date: 2026-06-15
"""
from alembic import op


revision = "202606150000"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS feedback (
            feedback_id UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
            thread_id   TEXT        NOT NULL,
            message_id  TEXT        NOT NULL,
            user_id     TEXT        NOT NULL,
            user_email  TEXT,
            helpful     BOOLEAN     NOT NULL,
            reasons     TEXT[]      NOT NULL DEFAULT '{}',
            comment     TEXT,
            question    TEXT        NOT NULL,
            answer      TEXT        NOT NULL,
            agent_name  TEXT        NOT NULL DEFAULT 'okta-one',
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT feedback_message_unique UNIQUE (thread_id, message_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_feedback_thread_id ON feedback (thread_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_feedback_user_id ON feedback (user_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_feedback_created_at ON feedback (created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_feedback_created_at")
    op.execute("DROP INDEX IF EXISTS idx_feedback_user_id")
    op.execute("DROP INDEX IF EXISTS idx_feedback_thread_id")
    op.execute("DROP TABLE IF EXISTS feedback")
