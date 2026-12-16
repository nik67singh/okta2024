-- ============================================================
-- Skills Schema
--
-- Tables:
--   agent_tools             → MCP server / tool definitions
--   documentcollections     → Kendra document collection metadata
--   kendraindex             → Kendra index ↔ collection mapping
--   kendradatasources       → Kendra datasource ↔ index mapping
--   skill                   → Skill definitions
--   skill_tool_config       → Skill ↔ tool associations
--   skill_category          → Skill categories
--   skill_utterance         → Training utterances for routing
--   skill_audit_log         → Append-only audit trail of skill changes
--
-- Views:
--   v_skill_router          → Skill routing data
--   v_skill_config          → Full skill configuration
-- ============================================================

CREATE EXTENSION IF NOT EXISTS vector;

-- ════════════════════════════════════════════════════════════════
-- PREREQUISITE TABLES
-- ════════════════════════════════════════════════════════════════

-- ── agent_tools ─────────────────────────────────────────────────
-- hitl_rules JSONB shape (per-tool gating rules; empty list means no rule-based gating):
--   [
--     { "type": "always", "decisions": ["approve", "reject"], "reason": "..." },
--     { "type": "arg_threshold", "arg": "params.amount", "op": ">", "value": 1000,
--       "decisions": ["approve", "reject", "respond"] },
--     { "type": "arg_match", "arg": "target_user", "op": "==", "value": "$self" },
--     { "type": "arg_match", "arg": "env", "op": "in", "value": ["prod", "staging"] },
--     { "type": "arg_present", "arg": "force", "negate": false },
--     { "type": "tool_pattern", "pattern": "^Delete.*" }
--   ]
-- Per-rule "decisions" defaults to ["approve","reject"] when omitted. When multiple
-- rules match, the allowed decision set is the intersection. Missing/unevaluable arg
-- on a triggered rule fails closed (gate). An empty hitl_rules list means no gating —
-- to always gate a tool, use [{"type": "always"}] explicitly.
CREATE TABLE IF NOT EXISTS agent_tools (
    tool_id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tool_server_name     TEXT,
    tool_name           TEXT,
    tool_server_url     TEXT,
    aws_secret_name     TEXT,
    ref_id_name         TEXT,                    -- connector_id used in IDGW token exchange; required for okta_bearer tools
    deleted_at          TIMESTAMP,
    last_modified_date  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_modified_user  VARCHAR(255),
    auth_method         TEXT NOT NULL DEFAULT 'none',
    hitl_rules          JSONB NOT NULL DEFAULT '[]'::jsonb,
    CONSTRAINT agent_tools_auth_method_check
        CHECK (auth_method = ANY (ARRAY['none', 'm2m_auth0', 'okta_bearer', 'okta_workload', 'api_key']))
);

CREATE INDEX IF NOT EXISTS idx_tool_server_name
    ON agent_tools (tool_server_name) WHERE deleted_at IS NULL;

-- ── documentcollections ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS documentcollections (
    collection_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_name     TEXT NOT NULL,
    collection_description TEXT,
    status              TEXT,
    is_deleted          BOOLEAN NOT NULL DEFAULT FALSE,
    last_modified_date  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_modified_user  VARCHAR(255)
);

-- ── kendraindex ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS kendraindex (
    mapping_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id       UUID NOT NULL REFERENCES documentcollections(collection_id) ON DELETE CASCADE,
    kendra_index_id     TEXT NOT NULL,
    is_deleted          BOOLEAN NOT NULL DEFAULT FALSE,
    last_modified_date  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_modified_user  VARCHAR(255)
);

-- ── kendradatasources ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS kendradatasources (
    mapping_id          UUID NOT NULL REFERENCES kendraindex(mapping_id) ON DELETE CASCADE,
    kendra_datasource_id TEXT NOT NULL,
    datasource_type     TEXT,
    is_deleted          BOOLEAN NOT NULL DEFAULT FALSE,
    last_modified_date  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_modified_user  VARCHAR(255),
    doc_detail_id       UUID,
    status              TEXT NOT NULL DEFAULT 'active',
    PRIMARY KEY (mapping_id, kendra_datasource_id)
);

CREATE INDEX IF NOT EXISTS idx_kendradatasources_type_deleted
    ON kendradatasources (datasource_type, is_deleted) WHERE (is_deleted = FALSE);

-- ════════════════════════════════════════════════════════════════
-- SKILLS TABLES
-- ════════════════════════════════════════════════════════════════

-- ── skill_category ─────────────────────────────────────────────
CREATE TABLE skill_category (
    category_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category_name       VARCHAR(100) NOT NULL UNIQUE,
    category_description TEXT,
    -- Observability routing (LangSmith trace separation):
    --   priority — sensitivity rank. NULL = unranked/non-sensitive. A category
    --              is treated as "sensitive" when priority >=
    --              SENSITIVE_PRIORITY_THRESHOLD (env, default 1), so its skill
    --              executions are traced to ``Okta_one_{category_name}``
    --              instead of the main LANGSMITH_PROJECT. Empty category_name
    --              on a sensitive priority = fail-safe (skill is not traced at
    --              all, never leaks into the main project).
    priority            INTEGER,
    deleted_at          TIMESTAMP,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by         VARCHAR(100) NOT NULL ,
    last_updated_by     VARCHAR(100) NOT NULL
);

-- ── skill ──────────────────────────────────────────────────────
CREATE TABLE skill (
    skill_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    skill_name          VARCHAR(100) NOT NULL,
    skill_description   TEXT NOT NULL,              -- used by router LLM for classification
    system_prompt_name  VARCHAR(200),               -- LangSmith Hub prompt reference
    collection_id       UUID,                       -- optional: links to Kendra document collection
    is_fga              BOOLEAN NOT NULL DEFAULT FALSE, -- not implemented yet

    -- Multi-skill routing & execution fields
    min_confidence      FLOAT DEFAULT 0.70,
    -- escalation_rule shape (consumed by LoadSkillNode + TopicClassifier):
    --   {
    --     "rules": [
    --       {
    --         "name": "harassment",                    -- human label, surfaces in logs
    --         "topics": ["filing a harassment complaint", ...],   -- semantic descriptions, NOT keywords
    --         "tool_id": "<uuid in agent_tools>",      -- MCP tool to invoke for the handoff
    --         "injected_params": { "priority": "high", ... }      -- merged into MCP tool args at call time
    --       },
    --       { "name": "termination", "topics": [...], "tool_id": "...", "injected_params": {...} }
    --     ]
    --   }
    -- Multiple rules per skill: each rule has its own topics, tool, and params.
    -- LLM classifier picks the most specific match. Empty/null = no escalation.
    escalation_rule     JSONB,
    -- guardrail_config shape:
    --   { "pii_policy": "allow|mask|block",
    --     "blocked_topics": ["personal medical advice", ...],   -- semantic descriptions
    --     "hitl_rules": [...] }
    guardrail_config    JSONB,
    -- a2a_config shape (a non-null value makes this an 'a2a' skill: the request is
    -- sent to a remote A2A agent instead of running the local tool loop):
    --   {
    --     "agent_card_url": "https://.../.well-known/agent-card.json",
    --     "request_auth":    { "method": "okta_bearer", "ref_id_name": "<connector_id>" },
    --     "agent_card_auth": { "method": "okta_bearer", "ref_id_name": "<connector_id>" },
    --     "aws_secret_name": "<optional secret for api_key / m2m auth>"
    --   }
    a2a_config          JSONB,
    embedding           vector(384),
    deleted_at          TIMESTAMP,
    created_at          TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMP NOT NULL DEFAULT NOW(),
    created_by          VARCHAR(100) NOT NULL,
    last_updated_by     VARCHAR(100) NOT NULL,
    status              VARCHAR(20) NOT NULL DEFAULT 'draft', -- 'draft', 'staging', 'pending', 'active', 'deactivated', 'failed'
    category_id         UUID NOT NULL REFERENCES skill_category(category_id) ON DELETE CASCADE,
    -- Skill versioning
    version             INTEGER NOT NULL DEFAULT 1,
    -- Ensure unique skill names per version
    CONSTRAINT skill_name_version_unique UNIQUE (skill_name, version),
    CONSTRAINT skill_status_check CHECK (
        status IN ('draft', 'staging', 'pending', 'active', 'deactivated', 'failed')
    )
);

CREATE INDEX skill_embedding_idx ON skill USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

-- Index for efficient version queries
CREATE INDEX idx_skill_name_version
    ON skill (skill_name, version, status)
    WHERE deleted_at IS NULL;

-- ── skill_tool_config ──────────────────────────────────────────
CREATE TABLE skill_tool_config (
    skill_id            UUID NOT NULL REFERENCES skill(skill_id),
    tool_id             UUID NOT NULL REFERENCES agent_tools(tool_id),
    injected_params     JSONB NOT NULL DEFAULT '{}',    -- hidden params auto-injected at call time.
    deleted_at          TIMESTAMP,
    created_at          TIMESTAMP NOT NULL DEFAULT NOW(),
    created_by          VARCHAR(100) NOT NULL,
    last_updated_by     VARCHAR(100) NOT NULL,
    PRIMARY KEY (skill_id, tool_id)
);

-- ── skill_utterance ────────────────────────────────────────────
-- utterance_type distinguishes authored/synthetic phrasings ('utterance')
-- from LLM-extracted topics ('topic') for topic-to-topic routing.
-- Mirrors migration 202607100000_ddl_skill_utterance_type.py.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'utterance_type_enum') THEN
        CREATE TYPE utterance_type_enum AS ENUM ('utterance', 'topic');
    END IF;
END$$;

CREATE TABLE skill_utterance (
    utterance_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    skill_id            UUID NOT NULL REFERENCES skill(skill_id) ON DELETE CASCADE,
    utterance_text      TEXT NOT NULL,
    embedding           vector(384),
    utterance_type      utterance_type_enum NOT NULL DEFAULT 'utterance',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by          VARCHAR(100) NOT NULL,
    last_updated_by     VARCHAR(100) NOT NULL,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX utterance_embedding_idx
    ON skill_utterance USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX utterance_skill_idx ON skill_utterance (skill_id);

CREATE INDEX utterance_type_skill_idx ON skill_utterance (utterance_type, skill_id);

-- ── skill_audit_log ────────────────────────────────────────────
-- Append-only audit trail of every change the Studio API makes to a skill.
-- Mirrors migration 202610290000_ddl_skill_audit_log.py.
--   changes    → only what changed, as {"<field>": {"from": <old>, "to": <new>}}
--   request_id → ties a row to the structlog ``audit`` event shipped to Splunk
CREATE TABLE IF NOT EXISTS skill_audit_log (
    audit_id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    skill_id            UUID NOT NULL REFERENCES skill(skill_id),
    action              VARCHAR(50) NOT NULL,
    changed_by          TEXT NOT NULL,
    changed_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    changes             JSONB NOT NULL DEFAULT '{}'::jsonb,
    request_id          TEXT
);

CREATE INDEX IF NOT EXISTS idx_skill_audit_log_skill_changed_at
    ON skill_audit_log (skill_id, changed_at DESC);

CREATE INDEX IF NOT EXISTS idx_skill_audit_log_changed_by_changed_at
    ON skill_audit_log (lower(changed_by), changed_at DESC);

-- Rows can never be edited or removed: any UPDATE or DELETE raises.
CREATE OR REPLACE FUNCTION skill_audit_log_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'skill_audit_log is append-only';
END
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS skill_audit_log_no_modify ON skill_audit_log;
CREATE TRIGGER skill_audit_log_no_modify
    BEFORE UPDATE OR DELETE ON skill_audit_log
    FOR EACH ROW EXECUTE FUNCTION skill_audit_log_append_only();

-- ── v_skill_router ─────────────────────────────────────────────
-- Lightweight view for the router - NO tool details
-- Includes utterance_count for observability
CREATE OR REPLACE VIEW v_skill_router AS
SELECT
    s.skill_id,
    s.skill_name,
    s.skill_description,
    s.version,
    -- Infer skill_type from config: a2a (remote agent), hybrid (both), rag (collection only), action (tools only or neither)
    CASE
        WHEN s.a2a_config IS NOT NULL THEN 'a2a'
        WHEN s.collection_id IS NOT NULL AND EXISTS (
            SELECT 1 FROM skill_tool_config stc
            WHERE stc.skill_id = s.skill_id AND stc.deleted_at IS NULL
        ) THEN 'hybrid'
        WHEN s.collection_id IS NOT NULL THEN 'rag'
        ELSE 'action'
    END AS skill_type,
    sc.category_name,  -- from skill_category via direct FK
    s.min_confidence,
    s.embedding,
    (SELECT COUNT(*) FROM skill_utterance su WHERE su.skill_id = s.skill_id) AS utterance_count,
    -- No longer read by the agent (trace routing uses category_name only). Kept
    -- because CREATE OR REPLACE VIEW cannot drop a column from an existing view.
    sc.priority AS category_priority
FROM skill s
LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
WHERE s.status = 'active'
  AND s.deleted_at IS NULL
ORDER BY s.skill_name;


-- ── v_skill_config ─────────────────────────────────────────────
-- Full config view - loaded AFTER routing selects a skill
-- Only returns the active version of each skill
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
    -- Infer skill_type from config: a2a (remote agent), hybrid (both), rag (collection only), action (tools only or neither)
    CASE
        WHEN s.a2a_config IS NOT NULL THEN 'a2a'
        WHEN s.collection_id IS NOT NULL AND st.tools_json IS NOT NULL THEN 'hybrid'
        WHEN s.collection_id IS NOT NULL THEN 'rag'
        ELSE 'action'
    END AS skill_type,
    sc.category_name,  -- from skill_category via direct FK
    s.escalation_rule,
    s.guardrail_config,
    s.embedding,
    st.tools_json   AS tools,
    kc.kendra_config,
    -- Appended at the END so CREATE OR REPLACE VIEW stays valid on an existing DB.
    s.a2a_config
FROM skill s
LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
LEFT JOIN skill_tools st ON st.skill_id = s.skill_id
LEFT JOIN kendra_configs kc ON kc.collection_id = s.collection_id
WHERE s.deleted_at IS NULL
ORDER BY s.skill_name;