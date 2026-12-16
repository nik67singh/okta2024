"""dml_clear_categories

Revision ID: 202604220000
Revises: 202604020000
Create Date: 2026-04-22 16:56:34.836732

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '202604220000'
down_revision: Union[str, None] = '202604020000'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    schema_name = "cs_external"
    conn = op.get_bind()
    conn.execute(sa.text(f"DELETE FROM {schema_name}.skill_utterance"))
    conn.execute(sa.text(f"DELETE FROM {schema_name}.skill_category"))


def downgrade() -> None:
    # DML migrations (data changes) typically cannot be reversed meaningfully.
    pass
