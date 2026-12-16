"""replace requires_hitl with hitl_rules in v_skill_config

Recreates v_skill_config so that each tool entry in tools_json carries
``hitl_rules`` (JSONB array from agent_tools) instead of the dead
``requires_hitl`` boolean (from skill_tool_config). hitl_gate.py reads
``tool_cfg["hitl_rules"]``; with the old view that key was absent so HITL
never fired for regular action skills (e.g. submit_hr_case on People Team
ServiceNow). Escalation-path tools were unaffected — they fetch from
agent_tools directly via get_agent_tool().

Also drops the now-unused ``requires_hitl`` column from skill_tool_config.
This brings the migration chain in line with create_skills_schema.sql.

Revision ID: 202607310002
Revises: 202607310001
Create Date: 2026-07-31
"""

from alembic import op


revision = "202607310002"
down_revision = "202607310001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the view first — it depends on requires_hitl; Postgres will refuse
    # to drop the column while the view still references it.
    op.execute("DROP VIEW IF EXISTS v_skill_config")

    op.execute("ALTER TABLE skill_tool_config DROP COLUMN IF EXISTS requires_hitl")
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


def downgrade() -> None:
    op.execute(
        "ALTER TABLE skill_tool_config ADD COLUMN IF NOT EXISTS requires_hitl BOOLEAN NOT NULL DEFAULT FALSE"
    )

    op.execute("DROP VIEW IF EXISTS v_skill_config")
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
                        'requires_hitl',    COALESCE(stc.requires_hitl, false),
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
