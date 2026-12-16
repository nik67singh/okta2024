"""Constrain skill.status to the six promotion-path lifecycle values.

Values: draft, staging, pending, active, deactivated, failed. 'active' stays lowercase
because agent_core and v_skill_config serve only status = 'active'. Legacy values
('approved', 'ready', anything else off-list) were never served, so they fall back to 'draft'.
Transitions are enforced server-side in Studio's API (skills/status.py), not in the DB.

Revision ID: 202610230000
Revises: 202610220002
Create Date: 2026-10-23
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610230000"
down_revision: Union[str, None] = "202610220002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE skill
        SET status = 'draft'
        WHERE status IS NULL
           OR status NOT IN ('draft', 'staging', 'pending', 'active', 'deactivated', 'failed')
        """
    )
    op.execute("ALTER TABLE skill DROP CONSTRAINT IF EXISTS skill_status_check")
    op.execute(
        """
        ALTER TABLE skill ADD CONSTRAINT skill_status_check CHECK (
            status IN ('draft', 'staging', 'pending', 'active', 'deactivated', 'failed')
        )
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE skill DROP CONSTRAINT IF EXISTS skill_status_check")
