"""dml_unbind prepare_it_case from Kota

Deletes only the Kota -> ``prepare_it_case`` row from ``skill_tool_config``.
The ``agent_tools`` row is left in place.

Revision ID: 202610090000
Revises: 202609220001
Create Date: 2026-10-09
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610090000"
down_revision: Union[str, None] = "202609220001"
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
