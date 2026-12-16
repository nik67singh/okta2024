"""dml_bind prepare_it_case to Kota

202610140000 deleted the Kota -> ``prepare_it_case`` row from ``skill_tool_config``
as a temporary removal for a prod release, after 202610090001 had re-created it.
Nothing restored it, so every environment past 202610140000 has Kota without the
tool. This re-inserts the row.

Inserts only when both the skill and the ``agent_tools`` row exist, so the foreign
keys cannot abort the migration.

Revision ID: 202610280000
Revises: 202610270000
Create Date: 2026-10-28
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610280000"
down_revision: Union[str, None] = "202610270000"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

CREATED_BY = "alembic_202610280000"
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
