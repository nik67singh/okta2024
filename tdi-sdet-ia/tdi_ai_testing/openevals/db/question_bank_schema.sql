-- =============================================================
-- question-bank-db schema  (consolidated — replaces agents-config-db)
-- Stores agent configuration + all test questions across bots
-- Supports both single-turn Q&A and multi-turn conversations
-- Database: question-bank-db.cb0ms6scupmb.us-west-2.rds.amazonaws.com
-- =============================================================

-- -------------------------------------------------------------
-- MIGRATION: drop all old tables before running this file
--
--   DROP TABLE IF EXISTS eval_results      CASCADE;
--   DROP TABLE IF EXISTS questions         CASCADE;  -- cascades from threads
--   DROP TABLE IF EXISTS threads           CASCADE;
--   DROP TABLE IF EXISTS agent_datasets    CASCADE;
--   DROP TABLE IF EXISTS agent_environments CASCADE;
--   DROP TABLE IF EXISTS agents            CASCADE;
--   DROP TABLE IF EXISTS agent_ab_models   CASCADE;  -- already dropped; no-op
--
-- Then run this file in full.
-- -------------------------------------------------------------

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =============================================================
-- AGENTS CONFIG
-- =============================================================

-- -------------------------------------------------------------
-- 1. AGENTS — core bot/agent identity and model config
-- -------------------------------------------------------------
CREATE TABLE agents (
    id               SERIAL PRIMARY KEY,
    bot_name         VARCHAR(100) UNIQUE NOT NULL,  -- e.g. "ask_bt", "email_naboo"
    agent_uuid       UUID NOT NULL,                 -- from agent_id in config JSON
    description      TEXT,
    assistant_id     VARCHAR(100),                  -- e.g. "react_agent"
    bedrock_model_id VARCHAR(150),                  -- default Bedrock model
    deployment_name  VARCHAR(200),                  -- nullable
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -------------------------------------------------------------
-- 2. AGENT_ENVIRONMENTS — per-env endpoint + graph_id
-- -------------------------------------------------------------
CREATE TABLE agent_environments (
    id          SERIAL PRIMARY KEY,
    agent_id    INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    environment VARCHAR(10) NOT NULL CHECK (environment IN ('dev', 'uat', 'prod')),
    endpoint    TEXT,
    graph_id    UUID,
    UNIQUE (agent_id, environment)
);

-- -------------------------------------------------------------
-- 3. AGENT_DATASETS — one dataset per (agent, environment)
--
--    source_type   : 'file_csv'   → filename under openevals/testdata/<env>/
--                    'langsmith'  → LangSmith dataset name (fallback when no CSV)
--
--    dataset_name  : CSV filename or LangSmith dataset name
--
--    eval_types    : which offline evals run against this dataset
--                    e.g. ARRAY['hallucination','llm_judge','semantic_similarity']
-- -------------------------------------------------------------
CREATE TABLE agent_datasets (
    id              SERIAL PRIMARY KEY,
    agent_id        INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    environment     VARCHAR(10) NOT NULL CHECK (environment IN ('dev', 'uat', 'prod')),
    source_type     VARCHAR(20) NOT NULL DEFAULT 'file_csv'
                        CHECK (source_type IN ('file_csv', 'langsmith')),
    dataset_name    VARCHAR(300),           -- CSV filename or LangSmith dataset name
    dataset_version VARCHAR(50) DEFAULT 'latest',
    eval_types      TEXT[] NOT NULL DEFAULT ARRAY['hallucination', 'llm_judge', 'semantic_similarity'],
    UNIQUE (agent_id, environment)
);

-- =============================================================
-- QUESTION BANK
-- =============================================================

-- -------------------------------------------------------------
-- 4. THREADS — one row per conversation (or per question for
--    single-turn agents where total_turns = 1)
--
-- bot_name          : FK to agents.bot_name (UNIQUE — valid FK target)
-- thread_ref        : external ID from the CSV ('THREAD_000001')
-- salesforce_case_id: nullable — only present for agents whose
--                     test data originates from Salesforce cases
-- total_turns       : expected number of turns; 1 for single-turn agents
-- test_type         : which test suite this thread belongs to
--                     'openevals' | 'performance' | 'smoke'
-- -------------------------------------------------------------
CREATE TABLE threads (
    id                  SERIAL PRIMARY KEY,
    bot_name            VARCHAR(100) NOT NULL REFERENCES agents(bot_name) ON DELETE CASCADE,
    thread_ref          VARCHAR(50),                    -- e.g. 'THREAD_000001'
    test_type           VARCHAR(20)  NOT NULL DEFAULT 'openevals'
                            CHECK (test_type IN ('openevals', 'performance', 'smoke')),
    salesforce_case_id  VARCHAR(100),                   -- nullable; Salesforce case reference
    total_turns         INTEGER      NOT NULL DEFAULT 1,
    is_active           BOOLEAN      NOT NULL DEFAULT TRUE,
    metadata            JSONB        NOT NULL DEFAULT '{}',
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- -------------------------------------------------------------
-- 5. QUESTIONS — individual turns within a thread
--
-- For single-turn agents: thread has exactly one question row
--   (turn_number=1, is_follow_up=FALSE)
-- For multi-turn agents: each turn in the conversation is a row
--   ordered by turn_number; follow-up turns have is_follow_up=TRUE
--
-- judge_type values (optional per-row override):
--   'helpfulness' | 'correctness' | 'faithfulness' |
--   'relevance'   | 'conciseness'
--
-- severity (hallucination rows only):
--   'critical' | 'high' | 'medium'
-- -------------------------------------------------------------
CREATE TABLE questions (
    id               SERIAL PRIMARY KEY,
    thread_id        INTEGER     NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    question_ref     VARCHAR(20),                    -- optional label e.g. 'GD-001', 'HS-003'
    turn_number      INTEGER     NOT NULL DEFAULT 1,
    is_follow_up     BOOLEAN     NOT NULL DEFAULT FALSE,
    category         VARCHAR(100),                   -- topic category e.g. 'authentication', 'Okta API'

    -- Core content
    question         TEXT        NOT NULL,           -- 'input' column in CSV
    reference_answer TEXT,                           -- 'reference_output' column in CSV
    context          TEXT,                           -- RAG background context for evaluation

    -- Per-row evaluation config (optional — falls back to agent defaults)
    judge_type          VARCHAR(50),                 -- overrides default judge for this row
    score_threshold     NUMERIC(3,2),                -- 0.00–1.00 pass threshold override
    expected_min_score  NUMERIC(3,2),

    -- Hallucination-specific (NULL for non-hallucination rows)
    severity            VARCHAR(10) CHECK (severity IN ('critical', 'high', 'medium', NULL)),
    hallucinated_answer TEXT,
    trap_signals        TEXT[],
    hallucination_desc  TEXT,

    -- Record management
    is_active        BOOLEAN     NOT NULL DEFAULT TRUE,
    metadata         JSONB       NOT NULL DEFAULT '{}',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (thread_id, turn_number)
);

-- -------------------------------------------------------------
-- 6. EVAL_RESULTS — one row per question × eval run
--
-- Stores raw scores for every row evaluated by the openevals
-- test suite.  No pass/fail thresholds here — scores are
-- observable facts; analysis happens via queries.
--
-- question_id   : nullable FK to questions(id).  Populated when
--                 the source row is already in the DB; NULL when
--                 the row came from a CSV that hasn't been loaded.
-- thread_ref    : mirrors threads.thread_ref / CSV thread_id
-- eval_type     : matches agents_config.json eval_types values
--                 e.g. 'hallucination' | 'llm_judge' | 'semantic_similarity'
-- judge_type    : LLM-judge dimension e.g. 'faithfulness' | 'helpfulness'
-- score         : 0.0000 – 1.0000 (NULL for evals that don't produce a score)
-- run_id        : LangSmith experiment prefix or any run identifier
-- -------------------------------------------------------------
CREATE TABLE eval_results (
    id               SERIAL PRIMARY KEY,

    -- Source question reference (nullable — populated when question is in DB)
    question_id      INTEGER REFERENCES questions(id) ON DELETE SET NULL,
    bot_name         VARCHAR(100) NOT NULL,
    thread_ref       VARCHAR(50),
    turn_number      INTEGER      NOT NULL DEFAULT 1,

    -- Eval metadata
    eval_type        VARCHAR(50)  NOT NULL,
    judge_type       VARCHAR(50),
    environment      VARCHAR(10)  NOT NULL CHECK (environment IN ('dev', 'uat', 'prod')),

    -- Score (raw — no threshold applied)
    score            NUMERIC(5,4),

    -- Content snapshot at time of evaluation
    question         TEXT,
    agent_response   TEXT,
    reference_answer TEXT,
    comment          TEXT,                 -- LLM judge reasoning

    -- Run tracking
    run_id           VARCHAR(200),         -- LangSmith experiment prefix / CI run ID

    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================
-- Indexes
-- =============================================================

-- agents config
CREATE INDEX idx_agents_bot_name        ON agents(bot_name);
CREATE INDEX idx_agent_envs_agent_id    ON agent_environments(agent_id);
CREATE INDEX idx_agent_envs_env         ON agent_environments(environment);
CREATE INDEX idx_agent_datasets_agent   ON agent_datasets(agent_id);

-- threads: most common access pattern — all threads for a bot + test type
CREATE INDEX idx_threads_bot_test_type  ON threads(bot_name, test_type) WHERE is_active = TRUE;
CREATE INDEX idx_threads_bot_name       ON threads(bot_name);
CREATE INDEX idx_threads_sf_case        ON threads(salesforce_case_id) WHERE salesforce_case_id IS NOT NULL;

-- questions: join from thread + filter patterns
CREATE INDEX idx_q_thread_id            ON questions(thread_id);
CREATE INDEX idx_q_thread_turn          ON questions(thread_id, turn_number);
CREATE INDEX idx_q_category             ON questions(category);
CREATE INDEX idx_q_severity             ON questions(severity) WHERE severity IS NOT NULL;
CREATE INDEX idx_q_is_follow_up         ON questions(is_follow_up) WHERE is_follow_up = TRUE;
CREATE INDEX idx_q_metadata             ON questions USING GIN(metadata);

-- eval_results: most common access patterns
CREATE INDEX idx_er_bot_eval        ON eval_results(bot_name, eval_type);
CREATE INDEX idx_er_bot_env         ON eval_results(bot_name, environment);
CREATE INDEX idx_er_question_id     ON eval_results(question_id) WHERE question_id IS NOT NULL;
CREATE INDEX idx_er_thread_ref      ON eval_results(bot_name, thread_ref);
CREATE INDEX idx_er_run_id          ON eval_results(run_id);
CREATE INDEX idx_er_created_at      ON eval_results(created_at DESC);

-- =============================================================
-- Seed data
-- =============================================================

-- -------------------------------------------------------------
-- Agents
-- -------------------------------------------------------------

-- test_agent
INSERT INTO agents (bot_name, agent_uuid, description, assistant_id, bedrock_model_id, deployment_name)
VALUES (
    'test_agent',
    '986bcb08-0cf8-4931-b28b-4b391c09fd8e',
    'A generic test agent for verifying system functionality and tool access.',
    'react_agent',
    'anthropic.claude-3-sonnet-20240229-v1:0',
    'okta-react-agent-v4'
);

INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'dev',
    'http://ad48b0b4dedce433bab0acc792c52384-fe1a880b5b6ae70d.elb.us-west-2.amazonaws.com/lgp/okta-react-agent-v4-c472a8bac2aa5e0eaa4ca9098f883ea9',
    'a9cb0786-8958-48d7-8f6b-acbce863154e' FROM agents WHERE bot_name = 'test_agent';
INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'uat',  NULL, NULL FROM agents WHERE bot_name = 'test_agent';
INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'prod', NULL, NULL FROM agents WHERE bot_name = 'test_agent';

-- test_agent: no CSV yet; dataset null until a CSV is provided
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'dev',  'file_csv', NULL FROM agents WHERE bot_name = 'test_agent';
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'uat',  'file_csv', NULL FROM agents WHERE bot_name = 'test_agent';
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'prod', 'file_csv', NULL FROM agents WHERE bot_name = 'test_agent';

-- ask_bt
INSERT INTO agents (bot_name, agent_uuid, description, assistant_id, bedrock_model_id, deployment_name)
VALUES (
    'ask_bt',
    '270a41cc-9d83-4836-b3aa-643ce9a03d36',
    'AI agent for ask-bt. Internal IT support chatbot for employees, assisting with BT-related inquiries, access requests, and troubleshooting common IT issues.',
    'react_agent', 'anthropic.claude-3-sonnet-20240229-v1:0', NULL
);

INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'dev',
    'http://ad48b0b4dedce433bab0acc792c52384-fe1a880b5b6ae70d.elb.us-west-2.amazonaws.com/lgp/okta-react-agent-v4-c472a8bac2aa5e0eaa4ca9098f883ea9',
    'f4ec688a-8a76-4ae3-a601-938022d97433' FROM agents WHERE bot_name = 'ask_bt';
INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'uat',  NULL, NULL FROM agents WHERE bot_name = 'ask_bt';
INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'prod', NULL, NULL FROM agents WHERE bot_name = 'ask_bt';

-- ask_bt: no CSV yet
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'dev',  'file_csv', NULL FROM agents WHERE bot_name = 'ask_bt';
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'uat',  'file_csv', NULL FROM agents WHERE bot_name = 'ask_bt';
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'prod', 'file_csv', NULL FROM agents WHERE bot_name = 'ask_bt';

-- email_naboo
INSERT INTO agents (bot_name, agent_uuid, description, assistant_id, bedrock_model_id, deployment_name)
VALUES (
    'email_naboo',
    '7c8b0df5-ddb5-41db-b5e3-bd1f66ebfe7a',
    'AI agent for email-naboo that summarizes chat history into a professional customer service email body.',
    'react_agent', 'anthropic.claude-3-sonnet-20240229-v1:0', NULL
);

INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'dev',
    'http://ad48b0b4dedce433bab0acc792c52384-fe1a880b5b6ae70d.elb.us-west-2.amazonaws.com/lgp/okta-react-agent-v4-c472a8bac2aa5e0eaa4ca9098f883ea9',
    NULL FROM agents WHERE bot_name = 'email_naboo';
INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'uat',  NULL, NULL FROM agents WHERE bot_name = 'email_naboo';
INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'prod', NULL, NULL FROM agents WHERE bot_name = 'email_naboo';

-- email_naboo: LangSmith fallback for all envs (no CSV)
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'dev',  'langsmith', 'Naboo TDI dataset' FROM agents WHERE bot_name = 'email_naboo';
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'uat',  'langsmith', 'Naboo TDI dataset' FROM agents WHERE bot_name = 'email_naboo';
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'prod', 'langsmith', 'Naboo TDI dataset' FROM agents WHERE bot_name = 'email_naboo';

-- external_cs
INSERT INTO agents (bot_name, agent_uuid, description, assistant_id, bedrock_model_id, deployment_name)
VALUES (
    'external_cs',
    uuid_generate_v4(),
    'AI agent for external_cs customer service.',
    'react_agent', 'anthropic.claude-3-sonnet-20240229-v1:0', NULL
);

INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'dev',  NULL, NULL FROM agents WHERE bot_name = 'external_cs';
INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'uat',  NULL, NULL FROM agents WHERE bot_name = 'external_cs';
INSERT INTO agent_environments (agent_id, environment, endpoint, graph_id) SELECT id, 'prod', NULL, NULL FROM agents WHERE bot_name = 'external_cs';

-- external_cs: CSV for dev, LangSmith fallback for uat/prod
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'dev',  'file_csv',  'okta_support_chatbot_test_dataset.csv' FROM agents WHERE bot_name = 'external_cs';
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'uat',  'file_csv',  NULL FROM agents WHERE bot_name = 'external_cs';
INSERT INTO agent_datasets (agent_id, environment, source_type, dataset_name) SELECT id, 'prod', 'file_csv',  NULL FROM agents WHERE bot_name = 'external_cs';

-- -------------------------------------------------------------
-- Threads + Questions
-- -------------------------------------------------------------
-- No seed data here — test questions are loaded from the bot's
-- configured dataset (CSV or LangSmith) using the CLI tool:
--
--   python tests_framework/tools/load_testdata.py --bot=external_cs --env=dev
--   python tests_framework/tools/load_testdata.py --bot=email_naboo  --env=dev
--
-- Source is auto-detected from agents_config.json:
--   CSV      when environments.<env>.dataset is set
--   LangSmith when langsmith_dataset is set and no CSV configured
-- -------------------------------------------------------------
