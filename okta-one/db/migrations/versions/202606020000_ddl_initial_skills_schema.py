"""initial skills schema

Mirrors scripts/create_skills_schema.sql. Uses raw SQL via op.execute() because
the schema relies on pgvector (vector(384), HNSW indexes) and views that don't
map cleanly to SQLAlchemy primitives.

Revision ID: 202606020000
Revises:
Create Date: 2026-06-02
"""
from alembic import op


revision = "202606020000"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Extension ─────────────────────────────────────────────────
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # ── agent_tools ───────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_tools (
            tool_id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tool_server_name    TEXT,
            tool_name           TEXT,
            tool_server_url     TEXT,
            aws_secret_name     TEXT,
            ref_id_name         TEXT,
            deleted_at          TIMESTAMP,
            last_modified_date  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_modified_user  VARCHAR(255),
            auth_method         TEXT NOT NULL DEFAULT 'none',
            CONSTRAINT agent_tools_auth_method_check
                CHECK (auth_method = ANY (ARRAY['none', 'm2m_auth0', 'okta_bearer', 'api_key']))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_tool_server_name
            ON agent_tools (tool_server_name) WHERE deleted_at IS NULL
        """
    )

    # ── documentcollections ───────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS documentcollections (
            collection_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            collection_name        TEXT NOT NULL,
            collection_description TEXT,
            status                 TEXT,
            is_deleted             BOOLEAN NOT NULL DEFAULT FALSE,
            last_modified_date     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_modified_user     VARCHAR(255)
        )
        """
    )

    # ── kendraindex ───────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS kendraindex (
            mapping_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            collection_id       UUID NOT NULL REFERENCES documentcollections(collection_id) ON DELETE CASCADE,
            kendra_index_id     TEXT NOT NULL,
            is_deleted          BOOLEAN NOT NULL DEFAULT FALSE,
            last_modified_date  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_modified_user  VARCHAR(255)
        )
        """
    )

    # ── kendradatasources ─────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS kendradatasources (
            mapping_id           UUID NOT NULL REFERENCES kendraindex(mapping_id) ON DELETE CASCADE,
            kendra_datasource_id TEXT NOT NULL,
            datasource_type      TEXT,
            is_deleted           BOOLEAN NOT NULL DEFAULT FALSE,
            last_modified_date   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_modified_user   VARCHAR(255),
            doc_detail_id        UUID,
            status               TEXT NOT NULL DEFAULT 'active',
            PRIMARY KEY (mapping_id, kendra_datasource_id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_kendradatasources_type_deleted
            ON kendradatasources (datasource_type, is_deleted) WHERE (is_deleted = FALSE)
        """
    )

    # ── skill_category ────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE skill_category (
            category_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            category_name        VARCHAR(100) NOT NULL UNIQUE,
            category_description TEXT,
            deleted_at           TIMESTAMP,
            created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by           VARCHAR(100) NOT NULL,
            last_updated_by      VARCHAR(100) NOT NULL
        )
        """
    )

    # ── skill ─────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE skill (
            skill_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            skill_name         VARCHAR(100) NOT NULL,
            skill_description  TEXT NOT NULL,
            system_prompt_name VARCHAR(200),
            collection_id      UUID,
            is_fga             BOOLEAN NOT NULL DEFAULT FALSE,
            min_confidence     FLOAT DEFAULT 0.70,
            escalation_rule    JSONB,
            guardrail_config   JSONB,
            embedding          vector(384),
            deleted_at         TIMESTAMP,
            created_at         TIMESTAMP NOT NULL DEFAULT NOW(),
            updated_at         TIMESTAMP NOT NULL DEFAULT NOW(),
            created_by         VARCHAR(100) NOT NULL,
            last_updated_by    VARCHAR(100) NOT NULL,
            status             VARCHAR(20) NOT NULL DEFAULT 'draft',
            category_id        UUID NOT NULL REFERENCES skill_category(category_id) ON DELETE CASCADE,
            version            INTEGER NOT NULL DEFAULT 1,
            CONSTRAINT skill_name_version_unique UNIQUE (skill_name, version),
            CONSTRAINT skill_status_check CHECK (
                status IN ('draft', 'staging', 'pending', 'active', 'deactivated', 'failed')
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS skill_embedding_idx ON skill
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_skill_name_version
            ON skill (skill_name, version, status)
            WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN skill.escalation_rule IS
        'Block and escalation rules for this skill.
Shape: {"rules": [
  {
    "name":           string,
    "type":           "escalation_message" | "escalation_tool",
    "topics":         [string],
    "message":        string   (escalation_message only — custom refusal shown to user),
    "tool_id":        uuid     (escalation_tool only — FK into agent_tools),
    "injected_params":{}       (escalation_tool only — merged with tool injected_params)
  }
]}.
Omitted "type" is treated as "escalation_tool".'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN skill.guardrail_config IS
        'Per-skill input/output guardrail settings.
Shape: {"pii_policy": "allow" | "mask-and-log" | "block", "pii_entities": [string]}.
Note: blocked_topics has been removed from this column.
      Block rules now live in escalation_rule.rules with type="escalation_message".'
        """
    )

    # ── skill_tool_config ─────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE skill_tool_config (
            skill_id        UUID NOT NULL REFERENCES skill(skill_id),
            tool_id         UUID NOT NULL REFERENCES agent_tools(tool_id),
            injected_params JSONB NOT NULL DEFAULT '{}',
            requires_hitl   BOOLEAN NOT NULL DEFAULT FALSE,
            deleted_at      TIMESTAMP,
            created_at      TIMESTAMP NOT NULL DEFAULT NOW(),
            created_by      VARCHAR(100) NOT NULL,
            last_updated_by VARCHAR(100) NOT NULL,
            PRIMARY KEY (skill_id, tool_id)
        )
        """
    )

    # ── skill_utterance ───────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE skill_utterance (
            utterance_id    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            skill_id        UUID NOT NULL REFERENCES skill(skill_id) ON DELETE CASCADE,
            utterance_text  TEXT NOT NULL,
            embedding       vector(384),
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_by      VARCHAR(100) NOT NULL,
            last_updated_by VARCHAR(100) NOT NULL,
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS utterance_embedding_idx
            ON skill_utterance USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64)
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS utterance_skill_idx ON skill_utterance (skill_id)")

    # ── v_skill_router ────────────────────────────────────────────
    op.execute(
        """
        CREATE OR REPLACE VIEW v_skill_router AS
        SELECT
            s.skill_id,
            s.skill_name,
            s.skill_description,
            s.version,
            CASE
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
            (SELECT COUNT(*) FROM skill_utterance su WHERE su.skill_id = s.skill_id) AS utterance_count
        FROM skill s
        LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
        WHERE s.status = 'active'
          AND s.deleted_at IS NULL
        ORDER BY s.skill_name
        """
    )

    # ── v_skill_config ────────────────────────────────────────────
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


def downgrade() -> None:
    # Drop in reverse dependency order. The vector extension is left in place
    # since it may be used by other schemas.
    op.execute("DROP VIEW IF EXISTS v_skill_config")
    op.execute("DROP VIEW IF EXISTS v_skill_router")

    op.execute("DROP TABLE IF EXISTS skill_utterance")
    op.execute("DROP TABLE IF EXISTS skill_tool_config")
    op.execute("DROP TABLE IF EXISTS skill")
    op.execute("DROP TABLE IF EXISTS skill_category")

    op.execute("DROP TABLE IF EXISTS kendradatasources")
    op.execute("DROP TABLE IF EXISTS kendraindex")
    op.execute("DROP TABLE IF EXISTS documentcollections")
    op.execute("DROP TABLE IF EXISTS agent_tools")
