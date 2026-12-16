"""New migration.

Revision ID: 202610140000
Revises: 202610120001
Create Date: 2026-10-14
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610140000"
down_revision: Union[str, None] = "202610120001"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

_TOOL_ID = "80cc131b-173d-4dc9-a201-af1538bfd6b4"
_KOTA_SKILL_ID = "270a41cc-9d83-4836-b3aa-643ce9a03d36"

def upgrade() -> None:
    removed = op.get_bind().exec_driver_sql(
        "DELETE FROM skill_tool_config WHERE skill_id = %s::uuid AND tool_id = %s::uuid",
        (_KOTA_SKILL_ID, _TOOL_ID),
    ).rowcount or 0
    print(f"Kota binding {'removed' if removed else 'not present'}.")


def downgrade() -> None:
    pass
