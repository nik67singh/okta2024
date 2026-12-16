"""dml_update kendra-mcp-v2 aws_secret_name

Repoints the ``kendra-mcp-v2`` KendraSearch tool's AWS secret name.

agent_tools: tool_id ``80cc131b-173d-4dc9-a201-af1538bfd6a3`` was seeded with
``aws_secret_name = 'mcp-servers-auth0-config-client-credentials-prod'``.
Repoint it to ``'mcp-servers-auth0-client-credentials'``. Gated on the
expected prior value so it is a no-op on re-runs or if already corrected.

Revision ID: 202607310001
Revises: 202607310000
Create Date: 2026-07-30
"""
from alembic import op


revision = "202607310001"
down_revision = "202607310000"
branch_labels = None
depends_on = None


_KENDRA_TOOL_ID = "80cc131b-173d-4dc9-a201-af1538bfd6a3"
_NEW_SECRET = "mcp-servers-auth0-client-credentials"
_OLD_SECRET = "mcp-servers-auth0-config-client-credentials-prod"


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        "UPDATE public.agent_tools SET aws_secret_name = %s "
        "WHERE tool_id = %s::uuid AND aws_secret_name = %s",
        (_NEW_SECRET, _KENDRA_TOOL_ID, _OLD_SECRET),
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        "UPDATE public.agent_tools SET aws_secret_name = %s "
        "WHERE tool_id = %s::uuid AND aws_secret_name = %s",
        (_OLD_SECRET, _KENDRA_TOOL_ID, _NEW_SECRET),
    )
