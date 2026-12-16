"""add protocol column to agent_tools, surface it in v_skill_config

backend/agent/scripts/create_skills_schema.sql (commit 130bf4e0, 2026-09-02,
A2A client support) added a `protocol` column to `agent_tools` — distinguishing
MCP tool servers from A2A remote agents — and a `'protocol'` key in
v_skill_config's per-tool tools_json, plus a uniqueness guard on A2A agent
URLs. That change was never backported into this Alembic chain, so any
database built from migrations alone (fresh Aurora, CI, a from-scratch local
DB bootstrapped via the "tables already exist, just refresh views" path in
scripts/dev-local.sh) is missing the column and fails with
`column t.protocol does not exist` when the dev-bootstrap SQL's version of
the view is applied against it.

This migration closes that gap, mirroring the shape of 202607310002 (which
did the same drop-view/alter-table/recreate-view dance for hitl_rules).

Revision ID: 202609240001
Revises: 202609240000
Create Date: 2026-09-24
"""

from alembic import op


revision: str = "202609240001"
down_revision: str = "202609240000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the view first — CREATE OR REPLACE VIEW cannot add a new source
    # column reference to an existing view definition's dependency graph in
    # a way that lets us just swap it in; recreating from scratch is simpler
    # and matches 202607310002's approach.
    op.execute("DROP VIEW IF EXISTS v_skill_config")

    op.execute(
        "ALTER TABLE agent_tools ADD COLUMN IF NOT EXISTS protocol TEXT NOT NULL DEFAULT 'mcp'"
    )
    op.execute(
        "ALTER TABLE agent_tools DROP CONSTRAINT IF EXISTS agent_tools_protocol_check"
    )
    op.execute(
        """
        ALTER TABLE agent_tools ADD CONSTRAINT agent_tools_protocol_check
            CHECK (protocol = ANY (ARRAY['mcp', 'a2a']))
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_tools_a2a_agent_url
            ON agent_tools (tool_server_url)
            WHERE protocol = 'a2a' AND deleted_at IS NULL
        """
    )

    op.execute(
        """
        CREATE OR REPLACE VIEW v_skill_config AS
        WITH skill_tools AS (
            SELECT
                stc.skill_id,
                json_agg(
                    json_build_object(
                        'tool_id',          t.tool_id,
                        'tool_name',        t.tool_name,
                        'tool_server_url',  t.tool_server_url,
                        'tool_server_name', t.tool_server_name,
                        'ref_id_name',      t.ref_id_name,
                        'auth_method',      t.auth_method,
                        'protocol',         t.protocol,
                        'hitl_rules',       COALESCE(t.hitl_rules, '[]'::jsonb),
                        'aws_secret_name',  t.aws_secret_name,
                        'injected_params',  COALESCE(stc.injected_params, '{}'::jsonb)
                    ) ORDER BY t.tool_server_name
                ) AS tools_json
            FROM skill_tool_config stc
            JOIN agent_tools t ON stc.tool_id = t.tool_id
                AND t.deleted_at IS NULL
            WHERE stc.deleted_at IS NULL
            GROUP BY stc.skill_id
        ),
        kendra_configs AS (
            SELECT
                dc.collection_id,
                jsonb_build_object(
                    'collection_id', dc.collection_id,
                    'kendra_index_datasource_map', COALESCE(
                        jsonb_object_agg(
                            ki.kendra_index_id,
                            (
                                SELECT string_agg(kds.kendra_datasource_id, ',')
                                FROM kendradatasources kds
                                WHERE kds.mapping_id = ki.mapping_id
                                  AND kds.is_deleted = FALSE
                            )
                        ),
                        '{}'::jsonb
                    )
                ) AS kendra_config
            FROM documentcollections dc
            JOIN kendraindex ki ON ki.collection_id = dc.collection_id
                AND ki.is_deleted = FALSE
            WHERE dc.is_deleted = FALSE
            GROUP BY dc.collection_id
        )
        SELECT
            s.skill_id,
            s.skill_name,
            s.skill_description,
            s.system_prompt_name,
            s.is_fga,
            s.version,
            s.status,
            CASE
                WHEN s.collection_id IS NOT NULL AND st.tools_json IS NOT NULL THEN 'hybrid'
                WHEN s.collection_id IS NOT NULL THEN 'rag'
                ELSE 'action'
            END AS skill_type,
            sc.category_name,
            s.escalation_rule,
            s.guardrail_config,
            s.embedding,
            st.tools_json   AS tools,
            kc.kendra_config
        FROM skill s
        LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
        LEFT JOIN skill_tools st ON st.skill_id = s.skill_id
        LEFT JOIN kendra_configs kc ON kc.collection_id = s.collection_id
        WHERE s.deleted_at IS NULL
        ORDER BY s.skill_name
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_skill_config")

    op.execute("DROP INDEX IF EXISTS idx_agent_tools_a2a_agent_url")
    op.execute(
        "ALTER TABLE agent_tools DROP CONSTRAINT IF EXISTS agent_tools_protocol_check"
    )
    op.execute("ALTER TABLE agent_tools DROP COLUMN IF EXISTS protocol")

    op.execute(
        """
        CREATE OR REPLACE VIEW v_skill_config AS
        WITH skill_tools AS (
            SELECT
                stc.skill_id,
                json_agg(
                    json_build_object(
                        'tool_id',          t.tool_id,
                        'tool_name',        t.tool_name,
                        'tool_server_url',  t.tool_server_url,
                        'tool_server_name', t.tool_server_name,
                        'ref_id_name',      t.ref_id_name,
                        'auth_method',      t.auth_method,
                        'hitl_rules',       COALESCE(t.hitl_rules, '[]'::jsonb),
                        'aws_secret_name',  t.aws_secret_name,
                        'injected_params',  COALESCE(stc.injected_params, '{}'::jsonb)
                    ) ORDER BY t.tool_server_name
                ) AS tools_json
            FROM skill_tool_config stc
            JOIN agent_tools t ON stc.tool_id = t.tool_id
                AND t.deleted_at IS NULL
            WHERE stc.deleted_at IS NULL
            GROUP BY stc.skill_id
        ),
        kendra_configs AS (
            SELECT
                dc.collection_id,
                jsonb_build_object(
                    'collection_id', dc.collection_id,
                    'kendra_index_datasource_map', COALESCE(
                        jsonb_object_agg(
                            ki.kendra_index_id,
                            (
                                SELECT string_agg(kds.kendra_datasource_id, ',')
                                FROM kendradatasources kds
                                WHERE kds.mapping_id = ki.mapping_id
                                  AND kds.is_deleted = FALSE
                            )
                        ),
                        '{}'::jsonb
                    )
                ) AS kendra_config
            FROM documentcollections dc
            JOIN kendraindex ki ON ki.collection_id = dc.collection_id
                AND ki.is_deleted = FALSE
            WHERE dc.is_deleted = FALSE
            GROUP BY dc.collection_id
        )
        SELECT
            s.skill_id,
            s.skill_name,
            s.skill_description,
            s.system_prompt_name,
            s.is_fga,
            s.version,
            s.status,
            CASE
                WHEN s.collection_id IS NOT NULL AND st.tools_json IS NOT NULL THEN 'hybrid'
                WHEN s.collection_id IS NOT NULL THEN 'rag'
                ELSE 'action'
            END AS skill_type,
            sc.category_name,
            s.escalation_rule,
            s.guardrail_config,
            s.embedding,
            st.tools_json   AS tools,
            kc.kendra_config
        FROM skill s
        LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
        LEFT JOIN skill_tools st ON st.skill_id = s.skill_id
        LEFT JOIN kendra_configs kc ON kc.collection_id = s.collection_id
        WHERE s.deleted_at IS NULL
        ORDER BY s.skill_name
        """
    )
