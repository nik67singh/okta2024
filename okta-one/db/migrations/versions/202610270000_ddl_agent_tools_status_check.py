"""Constrain agent_tools.status to the three tool states.

Values: active, pending, disabled (Studio's ToolStatus enum, BTGAI-3257). NULL or any other
value falls back to 'active', which is how Studio already displayed such rows. The backfill
sits in this ddl_ revision because the constraint cannot be added until it has run, the same
as 202610230000 does for skill.status.

Downgrade drops the constraint only; rows normalized to 'active' stay 'active'.

Revision ID: 202610270000
Revises: 202610230000
Create Date: 2026-10-27
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610270000"
down_revision: Union[str, None] = "202610230000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE agent_tools
        SET status = 'active'
        WHERE status IS NULL
           OR status NOT IN ('active', 'pending', 'disabled')
        """
    )
    op.execute("ALTER TABLE agent_tools DROP CONSTRAINT IF EXISTS agent_tools_status_check")
    op.execute(
        """
        ALTER TABLE agent_tools ADD CONSTRAINT agent_tools_status_check CHECK (
            status IN ('active', 'pending', 'disabled')
        )
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE agent_tools DROP CONSTRAINT IF EXISTS agent_tools_status_check")
