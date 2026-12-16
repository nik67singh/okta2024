"""Add skill-level A2A configuration and retire tool protocols.

Revision ID: 202610220000
Revises: 202610130000
Create Date: 2026-10-22

Upgrade also accepts databases configured manually for skill-level A2A.
Legacy A2A tool rows require explicit conversion before upgrading.
Downgrade removes stored per-skill A2A configuration.
"""

from alembic import op


revision: str = "202610220000"
down_revision: str = "202610130000"
branch_labels = None
depends_on = None


def _replace_skill_views(*, a2a_enabled: bool) -> None:
    a2a_case = "WHEN s.a2a_config IS NOT NULL THEN 'a2a'" if a2a_enabled else ""
    a2a_column = ",\n            s.a2a_config" if a2a_enabled else ""
    protocol_field = "" if a2a_enabled else "'protocol', t.protocol,"

    op.execute(
        f"""
        CREATE OR REPLACE VIEW v_skill_router AS
        SELECT
            s.skill_id,
            s.skill_name,
            s.skill_description,
            s.version,
            CASE
                {a2a_case}
                WHEN s.collection_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM skill_tool_config stc
                    WHERE stc.skill_id = s.skill_id AND stc.deleted_at IS NULL
                ) THEN 'hybrid'
                WHEN s.collection_id IS NOT NULL THEN 'rag'
                ELSE 'action'
            END AS skill_type,
            sc.category_name,
            s.min_confidence,
            s.embedding,
            (SELECT COUNT(*) FROM skill_utterance su WHERE su.skill_id = s.skill_id) AS utterance_count,
            sc.priority AS category_priority
        FROM skill s
        LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
        WHERE s.status = 'active'
          AND s.deleted_at IS NULL
        ORDER BY s.skill_name
        """
    )

    op.execute(
        f"""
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
                        'auth_method',     t.auth_method,
                        {protocol_field}
                        'hitl_rules',       COALESCE(t.hitl_rules, '[]'::jsonb),
                        'aws_secret_name',  t.aws_secret_name,
                        'injected_params',  COALESCE(stc.injected_params, '{{}}'::jsonb)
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
                        '{{}}'::jsonb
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
                {a2a_case}
                WHEN s.collection_id IS NOT NULL AND st.tools_json IS NOT NULL THEN 'hybrid'
                WHEN s.collection_id IS NOT NULL THEN 'rag'
                ELSE 'action'
            END AS skill_type,
            sc.category_name,
            s.escalation_rule,
            s.guardrail_config,
            s.embedding,
            st.tools_json AS tools,
            kc.kendra_config{a2a_column}
        FROM skill s
        LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
        LEFT JOIN skill_tools st ON st.skill_id = s.skill_id
        LEFT JOIN kendra_configs kc ON kc.collection_id = s.collection_id
        WHERE s.deleted_at IS NULL
        ORDER BY s.skill_name
        """
    )


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_attribute
                WHERE attrelid = 'agent_tools'::regclass
                  AND attname = 'protocol'
                  AND NOT attisdropped
            ) THEN
                IF EXISTS (SELECT 1 FROM agent_tools WHERE protocol <> 'mcp') THEN
                    RAISE EXCEPTION 'Convert legacy A2A tool rows to skill.a2a_config before upgrading';
                END IF;
            END IF;
        END
        $$
        """
    )

    op.execute("ALTER TABLE skill ADD COLUMN IF NOT EXISTS a2a_config JSONB")
    _replace_skill_views(a2a_enabled=True)

    op.execute("DROP INDEX IF EXISTS idx_agent_tools_a2a_agent_url")
    op.execute(
        "ALTER TABLE agent_tools DROP CONSTRAINT IF EXISTS agent_tools_protocol_check"
    )
    op.execute("ALTER TABLE agent_tools DROP COLUMN IF EXISTS protocol")


def downgrade() -> None:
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

    op.execute("DROP VIEW IF EXISTS v_skill_config")
    _replace_skill_views(a2a_enabled=False)
    op.execute("ALTER TABLE skill DROP COLUMN IF EXISTS a2a_config")