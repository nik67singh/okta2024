"""dml_register the UDP RAG search_knowledge_base MCP tool

Registers ``search_knowledge_base`` from the UDP RAG MCP server in ``agent_tools`` so
it can be bound to skills through ``skill_tool_config``. The row is ungated
(``hitl_rules`` = ``[]``): the tool only searches the knowledge base and writes nothing.

The insert is skipped when an active row with the same ``tool_name`` and
``tool_server_url`` already exists, so environments that registered the tool by hand
keep their row untouched. ``tool_id`` is left to its ``gen_random_uuid()`` default.

Authentication is ``okta_bearer``, which takes the caller's bearer token, so
``aws_secret_name`` and ``ref_id_name`` stay NULL.

Downgrade removes only the row this migration created, and only when no skill still
binds it through ``skill_tool_config``.

Revision ID: 202610200000
Revises: 202610190000
Create Date: 2026-10-20
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610200000"
down_revision: Union[str, None] = "202610190000"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

# Unique to this migration: the downgrade deletes only rows carrying it, so a tool row
# that already existed (and was skipped by the NOT EXISTS guard) is never removed.
CREATED_BY = "alembic_202610200000"

_TOOL_SERVER_NAME = "UDP RAG MCP"
_TOOL_NAME = "search_knowledge_base"
_TOOL_SERVER_URL = "http://udp-rag-retrieval.udp-rag.svc.cluster.local:8080/udp/rag/mcp"
_AUTH_METHOD = "okta_bearer"


def upgrade() -> None:
    inserted = op.get_bind().exec_driver_sql(
        "INSERT INTO agent_tools ("
        "  tool_server_name, tool_name, tool_server_url, aws_secret_name,"
        "  ref_id_name, auth_method, status, hitl_rules,"
        "  last_modified_date, last_modified_user"
        ") SELECT %s, %s, %s, NULL, NULL, %s, 'active', '[]'::jsonb, NOW(), %s"
        " WHERE NOT EXISTS ("
        "  SELECT 1 FROM agent_tools"
        "  WHERE tool_name = %s AND tool_server_url = %s AND deleted_at IS NULL"
        ")",
        (_TOOL_SERVER_NAME, _TOOL_NAME, _TOOL_SERVER_URL, _AUTH_METHOD,
         CREATED_BY, _TOOL_NAME, _TOOL_SERVER_URL),
    ).rowcount or 0
    print(f"{_TOOL_NAME} registered." if inserted else
          f"{_TOOL_NAME} already registered at {_TOOL_SERVER_URL} — left as-is.")


def downgrade() -> None:
    conn = op.get_bind()

    bindings = conn.exec_driver_sql(
        "SELECT count(*) FROM skill_tool_config stc"
        " JOIN agent_tools t ON t.tool_id = stc.tool_id"
        " WHERE t.tool_name = %s AND t.tool_server_url = %s AND t.last_modified_user = %s",
        (_TOOL_NAME, _TOOL_SERVER_URL, CREATED_BY),
    ).fetchone()
    remaining = (bindings[0] if bindings else 0) or 0
    if remaining:
        # A skill still depends on the tool; dropping the row would break that skill.
        print(f"{_TOOL_NAME} still bound to {remaining} skill(s) — tool row kept.")
        return

    deleted = conn.exec_driver_sql(
        "DELETE FROM agent_tools"
        " WHERE tool_name = %s AND tool_server_url = %s AND last_modified_user = %s",
        (_TOOL_NAME, _TOOL_SERVER_URL, CREATED_BY),
    ).rowcount or 0
    print(f"{_TOOL_NAME} unregistered." if deleted else
          f"{_TOOL_NAME} row not created by this migration — left as-is.")
