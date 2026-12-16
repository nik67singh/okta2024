"""legacy agent + space schema

Adds the Studio agent-management tables (`space`, `parent_agents`, `agent`) that
predate Alembic and were created out-of-band in the old langgraph-config-db.
Mirrors those tables' live definitions so the new okta-one-dev `agent` DB carries
the same schema. Raw SQL via op.execute() to match the rest of this repo's
migrations and reproduce the source DDL faithfully (FKs, checks, indexes).

Created in FK-dependency order: space + parent_agents first, then agent (which
references space, parent_agents, and the existing documentcollections table from
the initial skills schema).

Revision ID: 202606190000
Revises: 202606020000
Create Date: 2026-06-19
"""
from alembic import op


revision = "202606190000"
down_revision = "202606020000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── space ─────────────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS space (
            space_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            space_name          TEXT NOT NULL,
            space_description   TEXT,
            is_active           BOOLEAN NOT NULL DEFAULT TRUE,
            last_modified_date  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_modified_user  VARCHAR
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_space_name ON space (space_name)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_space_active ON space (is_active)")

    # ── parent_agents ─────────────────────────────────────────────
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS parent_agents (
            parent_agent_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            parent_agent_name         VARCHAR NOT NULL,
            description               TEXT,
            routing_strategy          VARCHAR DEFAULT 'sequential',
            llm_config                JSONB,
            prompt_template           TEXT,
            is_active                 BOOLEAN DEFAULT TRUE,
            created_at                TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at                TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_by                VARCHAR,
            config_metadata           JSONB,
            parent_agent_prompt_name  VARCHAR DEFAULT 'default_prompt',
            CONSTRAINT parent_agents_routing_strategy_check
                CHECK (routing_strategy = ANY (ARRAY['sequential', 'parallel', 'conditional', 'dynamic']))
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_parent_agents_name ON parent_agents (parent_agent_name)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_parent_agents_id ON parent_agents (parent_agent_id)")

    # ── agent ─────────────────────────────────────────────────────
    # FKs: space_id -> space, collection_id -> documentcollections (from the
    # initial skills schema), parent_agent_id -> parent_agents (ON DELETE CASCADE).
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agent (
            agent_id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            agent_name            TEXT NOT NULL,
            agent_description     TEXT,
            collection_id         UUID,
            is_fga                BOOLEAN DEFAULT FALSE,
            is_deleted            BOOLEAN NOT NULL DEFAULT FALSE,
            last_modified_date    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_modified_user    VARCHAR,
            question_prompt       TEXT,
            execution_order       INTEGER DEFAULT 0,
            routing_condition     JSONB,
            is_required           BOOLEAN DEFAULT TRUE,
            parent_agent_id       UUID,
            answer_prompt_name    VARCHAR,
            space_id              UUID NOT NULL,
            guardrail_id          TEXT,
            guardrail_version     TEXT,
            tracing_project_name  VARCHAR DEFAULT NULL,
            CONSTRAINT agent_space_fk
                FOREIGN KEY (space_id) REFERENCES space (space_id),
            CONSTRAINT agent_collection_id_fkey
                FOREIGN KEY (collection_id) REFERENCES documentcollections (collection_id),
            CONSTRAINT fk_agent_parent_agent
                FOREIGN KEY (parent_agent_id) REFERENCES parent_agents (parent_agent_id) ON DELETE CASCADE
        )
        """
    )


def downgrade() -> None:
    # Reverse FK order.
    op.execute("DROP TABLE IF EXISTS agent")
    op.execute("DROP TABLE IF EXISTS parent_agents")
    op.execute("DROP TABLE IF EXISTS space")
