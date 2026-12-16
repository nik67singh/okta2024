"""dml_register the prepare_it_case tool and bind it to Kota

``prepare_it_case`` is the classifier that decides whether an IT request becomes a
Lighthouse request form (RITM) or an incident (INC). It is the tool the whole
IT-case eval grades, and Kota's system prompt
(``ask-bt-system-prompt-test``) instructs the model to call it FIRST for any IT
request, before ``create_incident``.

It reached the local DB by hand and was never captured anywhere reproducible:
there is no ``agent_tools`` row for it in ``backend/agent/scripts/local/seed_data.sql``
(which registers ``create_incident``, ``get_incident``, ``update_incident``,
``prepare_hr_case``, ``prepare_te_case``), none in
``db/migrations/versions/data/202607290001_prod_seed.sql``, and no migration
inserts one. So any environment built from the seeds or the migration chain has
Kota pointing at a prompt that calls a tool the agent cannot see, and every IT row
falls through to ``create_incident`` — the exact failure mode
``202609180001`` removed.

This migration makes the binding reproducible. Two rows:

1. ``agent_tools`` — the tool itself, on the shared ServiceNow MCP server.
   ``tool_server_url`` / ``tool_server_name`` / ``aws_secret_name`` /
   ``auth_method`` / ``ref_id_name`` are copied live from ``prepare_hr_case``'s
   row rather than hardcoded, since both tools live on the same MCP server and
   must always agree — copying at migration time means this can never drift
   from its source of truth the way a duplicated literal could. Falls back to
   the hardcoded values below only if ``prepare_hr_case`` is itself absent.
2. ``skill_tool_config`` — binds it to Kota (``270a41cc-…``) so ``load_skill``
   includes it in the tools bound for that skill.

``hitl_rules`` is deliberately ``[]`` — **ungated**. ``prepare_it_case`` only reads
the form/category catalogue and returns a routing decision; it writes nothing to
ServiceNow. ``create_incident`` is the call that writes, and it keeps its
``{"type": "always"}`` gate. This asymmetry is what lets the IT-case eval observe
the routing decision on every row while never creating a real incident.

The ``tool_id`` is pinned to the value already live locally
(``80cc131b-173d-4dc9-a201-af1538bfd6b4``) rather than generated, so environments
converge on one id and ``skill_tool_config`` rows stay portable. Note this differs
from KendraSearch's ``80cc131b-173d-4dc9-a201-af1538bfd6a3`` only in the last two
characters (``b4`` vs ``a3``) — easy to misread.

Both inserts are ``ON CONFLICT DO NOTHING`` against their primary keys
(``agent_tools_pkey`` on ``tool_id``; ``skill_tool_config_pkey`` on
``(skill_id, tool_id)``), so re-running is a no-op and an environment that already
has the tool is left untouched. The Kota binding is skipped with a warning when
the skill is absent, since ``skill_tool_config.skill_id`` is a foreign key into
``skill`` and inserting blind would abort the migration.

Downgrade removes the Kota binding and the tool row, in that order (FK), but only
if no OTHER skill still binds the tool — removing a tool another skill depends on
would break that skill silently.

Revision ID: 202609220001
Revises: 202609180001
Create Date: 2026-09-22
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202609220001"
down_revision: Union[str, None] = "202609180001"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

# Unique to this migration: the downgrade deletes only rows carrying it, so a tool
# row or Kota binding that already existed (and was skipped by ON CONFLICT DO
# NOTHING on upgrade) is never removed. "alembic_migration_script" is shared.
CREATED_BY = "alembic_202609220001"

# NB: ...6b4, not KendraSearch's ...6a3.
_TOOL_ID = "80cc131b-173d-4dc9-a201-af1538bfd6b4"
_TOOL_NAME = "prepare_it_case"
_KOTA_SKILL_ID = "270a41cc-9d83-4836-b3aa-643ce9a03d36"
_REFERENCE_TOOL_NAME = "prepare_hr_case"

# Fallback only — used if prepare_hr_case itself is absent. Matches its values
# as of this migration; the live copy in upgrade() is authoritative whenever
# prepare_hr_case exists.
_FALLBACK_SERVER_NAME = "servicenow"
_FALLBACK_SERVER_URL = (
    "http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com"
    "/servicenow/mcp"
)
_FALLBACK_AWS_SECRET_NAME = "okta_bearer"
_FALLBACK_AUTH_METHOD = "okta_bearer"
_FALLBACK_REF_ID_NAME = "servicenow"


def upgrade() -> None:
    conn = op.get_bind()

    reference = conn.exec_driver_sql(
        "SELECT tool_server_name, tool_server_url, aws_secret_name, auth_method, "
        "ref_id_name FROM agent_tools WHERE tool_name = %s AND deleted_at IS NULL "
        "LIMIT 1",
        (_REFERENCE_TOOL_NAME,),
    ).fetchone()
    if reference:
        server_name, server_url, aws_secret_name, auth_method, ref_id_name = reference
        print(f"Copying connection fields from {_REFERENCE_TOOL_NAME} "
              f"(server_url={server_url}).")
    else:
        server_name = _FALLBACK_SERVER_NAME
        server_url = _FALLBACK_SERVER_URL
        aws_secret_name = _FALLBACK_AWS_SECRET_NAME
        auth_method = _FALLBACK_AUTH_METHOD
        ref_id_name = _FALLBACK_REF_ID_NAME
        print(f"WARNING: {_REFERENCE_TOOL_NAME} not found — falling back to "
              f"hardcoded connection fields (server_url={server_url}).")

    inserted = conn.exec_driver_sql(
        "INSERT INTO agent_tools ("
        "  tool_id, tool_server_name, tool_name, tool_server_url, aws_secret_name,"
        "  ref_id_name, auth_method, status, hitl_rules,"
        "  last_modified_date, last_modified_user"
        ") VALUES ("
        "  %s::uuid, %s, %s, %s, %s, %s, %s, 'active', '[]'::jsonb, NOW(), %s"
        ") ON CONFLICT (tool_id) DO NOTHING",
        (_TOOL_ID, server_name, _TOOL_NAME, server_url, aws_secret_name,
         ref_id_name, auth_method, CREATED_BY),
    ).rowcount or 0
    if inserted:
        print(f"{_TOOL_NAME} registered (tool_id={_TOOL_ID}, ungated).")
    else:
        # ON CONFLICT DO NOTHING also fires for a soft-deleted row, which
        # v_skill_config filters out (deleted_at IS NULL) — Kota would still not
        # see the tool while this migration reported it registered. Reactivating
        # would silently undo someone's deliberate delete, so fail loudly instead.
        soft_deleted = conn.exec_driver_sql(
            "SELECT deleted_at FROM agent_tools WHERE tool_id = %s::uuid",
            (_TOOL_ID,),
        ).fetchone()
        if soft_deleted and soft_deleted[0] is not None:
            raise RuntimeError(
                f"agent_tools row {_TOOL_ID} ({_TOOL_NAME}) exists but is "
                f"soft-deleted (deleted_at={soft_deleted[0]}); the router cannot see "
                "it. Restore or hard-delete that row, then re-run this migration."
            )
        print(f"{_TOOL_NAME} already registered — left as-is.")

    kota = conn.exec_driver_sql(
        "SELECT 1 FROM skill WHERE skill_id = %s::uuid AND deleted_at IS NULL",
        (_KOTA_SKILL_ID,),
    ).fetchone()
    if not kota:
        # skill_tool_config.skill_id is an FK; inserting blind would abort.
        print(f"WARNING: Kota ({_KOTA_SKILL_ID}) not found — {_TOOL_NAME} registered "
              "but NOT bound to any skill. The agent cannot call it until it is.")
        return

    bound = conn.exec_driver_sql(
        "INSERT INTO skill_tool_config ("
        "  skill_id, tool_id, injected_params, created_by, last_updated_by"
        ") VALUES (%s::uuid, %s::uuid, '{}'::jsonb, %s, %s)"
        " ON CONFLICT (skill_id, tool_id) DO NOTHING",
        (_KOTA_SKILL_ID, _TOOL_ID, CREATED_BY, CREATED_BY),
    ).rowcount or 0
    if not bound:
        # Same trap as the tool row: a soft-deleted binding is invisible to
        # v_skill_config, so "already present" would be false reassurance.
        soft_deleted = conn.exec_driver_sql(
            "SELECT deleted_at FROM skill_tool_config "
            "WHERE skill_id = %s::uuid AND tool_id = %s::uuid",
            (_KOTA_SKILL_ID, _TOOL_ID),
        ).fetchone()
        if soft_deleted and soft_deleted[0] is not None:
            raise RuntimeError(
                f"skill_tool_config binding Kota->{_TOOL_NAME} exists but is "
                f"soft-deleted (deleted_at={soft_deleted[0]}); Kota cannot call the "
                "tool. Restore or hard-delete that row, then re-run this migration."
            )
    print(f"Kota binding {'created' if bound else 'already present'}.")


def downgrade() -> None:
    conn = op.get_bind()

    conn.exec_driver_sql(
        "DELETE FROM skill_tool_config "
        "WHERE skill_id = %s::uuid AND tool_id = %s::uuid AND created_by = %s",
        (_KOTA_SKILL_ID, _TOOL_ID, CREATED_BY),
    )

    others = conn.exec_driver_sql(
        "SELECT count(*) FROM skill_tool_config WHERE tool_id = %s::uuid",
        (_TOOL_ID,),
    ).fetchone()
    remaining = (others[0] if others else 0) or 0
    if remaining:
        # Another skill still depends on it; dropping the row would break that skill.
        print(f"{_TOOL_NAME} still bound to {remaining} other skill(s) — "
              "tool row kept.")
        return

    deleted = conn.exec_driver_sql(
        "DELETE FROM agent_tools WHERE tool_id = %s::uuid AND last_modified_user = %s",
        (_TOOL_ID, CREATED_BY),
    ).rowcount or 0
    print(f"{_TOOL_NAME} unregistered." if deleted else
          f"{_TOOL_NAME} row not created by this migration — left as-is.")
