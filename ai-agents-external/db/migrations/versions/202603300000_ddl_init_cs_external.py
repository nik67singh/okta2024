"""ddl_init_cs_external

Revision ID: 202603300000
Revises: None
Create Date: 2026-03-30 16:41:09.469912

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '202603300000'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


class SqlExecutor:
    def __init__(self, conn):
        self.conn = conn

    def update(self, statement: str):
        self.conn.execute(sa.text(statement))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


def upgrade() -> None:
    schema_name = "cs_external"
    with SqlExecutor(conn=op.get_bind()) as executor:
        executor.update("CREATE EXTENSION IF NOT EXISTS vector;")
        executor.update(f"CREATE SCHEMA IF NOT EXISTS {schema_name};")
        executor.update(f"""
            CREATE TABLE IF NOT EXISTS {schema_name}.tool (
                tool_id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                mcp_server_name     TEXT,
                tool_names          TEXT[],
                mcp_url             TEXT,
                aws_secret_name     TEXT,
                is_deleted          BOOLEAN NOT NULL DEFAULT FALSE,
                last_modified_date  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_modified_user  VARCHAR(255),
                tool_prompt         TEXT,
                sub_agent_prompt    TEXT,
                requires_hitl       BOOLEAN DEFAULT FALSE
            );
        """)
        executor.update(f"CREATE INDEX IF NOT EXISTS idx_tool_mcp_server_name ON {schema_name}.tool (mcp_server_name) WHERE (NOT is_deleted);")
        executor.update(f"COMMENT ON COLUMN {schema_name}.tool.tool_prompt IS 'Tool-specific prompt used for configuring tool behavior';")
        executor.update(f"COMMENT ON COLUMN {schema_name}.tool.sub_agent_prompt IS 'Sub-agent prompt used for MCP server-specific sub-agents';")
        executor.update(f"COMMENT ON COLUMN {schema_name}.tool.requires_hitl IS 'When human in the loop is needed';")
        executor.update(f"""
             CREATE TABLE IF NOT EXISTS {schema_name}.skill (
                skill_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                skill_name          VARCHAR(100) NOT NULL UNIQUE,
                skill_description   TEXT NOT NULL,              -- used by router LLM for classification
                system_prompt_name  VARCHAR(200),               -- LangSmith Hub prompt reference
                is_enabled          BOOLEAN NOT NULL DEFAULT TRUE,  -- kill switch, no redeploy needed
                priority            INT NOT NULL DEFAULT 0,         -- tiebreaker for ambiguous routing
                collection_id       UUID,                       -- optional: links to Kendra document collection
                is_fga              BOOLEAN NOT NULL DEFAULT FALSE,
                skill_type          VARCHAR(20) NOT NULL DEFAULT 'hybrid', -- 'rag', 'action', 'hybrid'
                min_confidence      FLOAT DEFAULT 0.70,
                escalation_rule     JSONB,
                pii_policy          VARCHAR(50) DEFAULT 'mask',
                guardrail_config    JSONB, -- use custom options.
                embedding           vector(384),
                is_deleted          BOOLEAN NOT NULL DEFAULT FALSE,
                created_at          TIMESTAMP NOT NULL DEFAULT NOW(),
                updated_at          TIMESTAMP NOT NULL DEFAULT NOW(),
                created_by          VARCHAR(100) NOT NULL,
                last_updated_by     VARCHAR(100) NOT NULL
            );
        """)
        executor.update(f"CREATE INDEX IF NOT EXISTS skill_embedding_idx ON {schema_name}.skill USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);")
        executor.update(f"""
             CREATE TABLE IF NOT EXISTS {schema_name}.skill_tool_config (
                skill_id            UUID NOT NULL REFERENCES {schema_name}.skill(skill_id),
                tool_id             UUID NOT NULL REFERENCES {schema_name}.tool(tool_id),
                injected_params     JSONB NOT NULL DEFAULT '{{}}',    -- hidden params auto-injected at call time
                requires_hitl       BOOLEAN NOT NULL DEFAULT FALSE, -- skill-level HITL override per tool
                is_deleted          BOOLEAN NOT NULL DEFAULT FALSE,
                created_at          TIMESTAMP NOT NULL DEFAULT NOW(),
                created_by          VARCHAR(100) NOT NULL,
                last_updated_by     VARCHAR(100) NOT NULL,
                PRIMARY KEY (skill_id, tool_id)
             );
        """)
        executor.update(f"""
             CREATE TABLE IF NOT EXISTS {schema_name}.skill_category (
                category_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                category_name       VARCHAR(100) NOT NULL UNIQUE,
                category_description TEXT,
                embedding           vector(384),        -- optional, for Tier-1 category routing
                is_deleted          BOOLEAN NOT NULL DEFAULT FALSE,
                created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                created_by         VARCHAR(100) NOT NULL ,
                last_updated_by     VARCHAR(100) NOT NULL
            );
        """)
        executor.update(f"""
             CREATE TABLE IF NOT EXISTS {schema_name}.skill_category_mapping (
                skill_id            UUID NOT NULL REFERENCES {schema_name}.skill(skill_id) ON DELETE CASCADE,
                category_id         UUID NOT NULL REFERENCES {schema_name}.skill_category(category_id) ON DELETE CASCADE,
                context_description TEXT,
                is_primary          BOOLEAN NOT NULL DEFAULT FALSE,
                created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (skill_id, category_id)
            );
        """)
        executor.update(f"""
             CREATE TABLE IF NOT EXISTS {schema_name}.skill_utterance (
                utterance_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                skill_id            UUID NOT NULL REFERENCES {schema_name}.skill(skill_id) ON DELETE CASCADE,
                category_id         UUID REFERENCES {schema_name}.skill_category(category_id),  -- NULL = generic
                utterance_text      TEXT NOT NULL,
                embedding           vector(384),
                is_synthetic        BOOLEAN NOT NULL DEFAULT FALSE, 
                created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                created_by          VARCHAR(100) NOT NULL,
                last_updated_by     VARCHAR(100) NOT NULL
            );
        """)
        executor.update(f"CREATE INDEX IF NOT EXISTS utterance_embedding_idx ON {schema_name}.skill_utterance USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);")
        executor.update(f"CREATE INDEX IF NOT EXISTS utterance_skill_idx ON {schema_name}.skill_utterance (skill_id);")
        executor.update(f"CREATE INDEX IF NOT EXISTS utterance_category_idx ON {schema_name}.skill_utterance (category_id);")


def downgrade() -> None:
    # DDL migrations must implement downgrade() to keep the chain reversible.
    # Replace this raise with the inverse operations (op.drop_table, op.drop_column, etc.).
    raise NotImplementedError("downgrade() not implemented — required for DDL migrations")
