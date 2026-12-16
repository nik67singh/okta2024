"""drop feedback (thread_id, message_id) unique constraint

Feedback is now append-only: each submission on a message inserts a new row
rather than overwriting the prior one, preserving the full history of how a
user rated a message over time. Drops the UNIQUE (thread_id, message_id)
constraint that previously forced upserts. The feedback_id UUID PK still
uniquely identifies each row.

Note: downgrade re-adds the constraint and will fail if duplicate
(thread_id, message_id) rows already exist -- inherent to reverting
append-only data.

Revision ID: 202607240001
Revises: 202607240000
Create Date: 2026-07-24
"""
from alembic import op


revision = "202607240001"
down_revision = "202607240000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE feedback DROP CONSTRAINT IF EXISTS feedback_message_unique"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE feedback "
        "ADD CONSTRAINT feedback_message_unique UNIQUE (thread_id, message_id)"
    )
