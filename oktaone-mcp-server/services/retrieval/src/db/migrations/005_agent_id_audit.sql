-- Migration 005: add agent_id to query audit tables
--
-- Stores the Okta agent identity alongside the user so the audit log captures
-- compound identity (who the user was AND which agent acted on their behalf).
-- NULL means the query came directly from a user, not via an agent.

ALTER TABLE rag_queries
    ADD COLUMN IF NOT EXISTS agent_id text;

ALTER TABLE rag_query_sources
    ADD COLUMN IF NOT EXISTS agent_id text;

CREATE INDEX IF NOT EXISTS rag_queries_agent_id_idx
    ON rag_queries (agent_id) WHERE agent_id IS NOT NULL;
