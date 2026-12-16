"""dml_rebind prepare_it_case to Kota

Re-inserts the Kota -> ``prepare_it_case`` row into ``skill_tool_config``
(removed by 202610090000). Inserts only when both the skill and the
``agent_tools`` row exist, so the foreign keys cannot abort the migration.

Revision ID: 202610090001
Revises: 202610090000
Create Date: 2026-10-09
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610090001"
down_revision: Union[str, None] = "202610090000"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

CREATED_BY = "alembic_202610090001"
_TOOL_ID = "80cc131b-173d-4dc9-a201-af1538bfd6b4"
_KOTA_SKILL_ID = "270a41cc-9d83-4836-b3aa-643ce9a03d36"


def upgrade() -> None:
    bound = op.get_bind().exec_driver_sql(
        "INSERT INTO skill_tool_config ("
        "  skill_id, tool_id, injected_params, created_by, last_updated_by"
        ") SELECT %s::uuid, %s::uuid, '{}'::jsonb, %s, %s "
        "WHERE EXISTS (SELECT 1 FROM skill WHERE skill_id = %s::uuid AND deleted_at IS NULL) "
        "AND EXISTS (SELECT 1 FROM agent_tools WHERE tool_id = %s::uuid AND deleted_at IS NULL) "
        "ON CONFLICT (skill_id, tool_id) DO NOTHING",
        (_KOTA_SKILL_ID, _TOOL_ID, CREATED_BY, CREATED_BY, _KOTA_SKILL_ID, _TOOL_ID),
    ).rowcount or 0
    print("Kota binding created." if bound else
          "Kota binding not created (already present, or skill/tool row missing).")


def downgrade() -> None:
    op.get_bind().exec_driver_sql(
        "DELETE FROM skill_tool_config "
        "WHERE skill_id = %s::uuid AND tool_id = %s::uuid AND created_by = %s",
        (_KOTA_SKILL_ID, _TOOL_ID, CREATED_BY),
    )
