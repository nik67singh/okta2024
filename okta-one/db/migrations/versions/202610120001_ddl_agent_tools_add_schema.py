"""Store MCP tool descriptions and input schemas.

Revision ID: 202610120001
Revises: 202610120000
Create Date: 2026-10-12
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610120001"
down_revision: Union[str, None] = "202610120000"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE agent_tools
            ADD COLUMN IF NOT EXISTS tool_description TEXT,
            ADD COLUMN IF NOT EXISTS input_schema JSONB
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE agent_tools
            DROP COLUMN IF EXISTS input_schema,
            DROP COLUMN IF EXISTS tool_description
        """
    )
