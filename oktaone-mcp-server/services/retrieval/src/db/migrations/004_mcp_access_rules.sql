-- Migration 004: MCP access control + per-user daily rate limiting
--
-- Default deny: callers must have an explicit row to use any MCP tool.
-- daily_limit is enforced by the Valkey rate counter in access.py.
-- expires_at NULL = no expiry.

CREATE TABLE IF NOT EXISTS mcp_access_rules (
    id          serial      PRIMARY KEY,
    user_id     text,                               -- Okta UUID; NULL matches any user
    agent_id    text,                               -- MCP agent client_id; NULL matches any agent
    daily_limit int         NOT NULL DEFAULT 100,
    granted_by  text        NOT NULL,               -- who approved this (email or system)
    expires_at  timestamptz,                        -- NULL = no expiry
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT mcp_access_at_least_one
        CHECK (user_id IS NOT NULL OR agent_id IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS mcp_access_rules_user_id_idx
    ON mcp_access_rules (user_id)  WHERE user_id  IS NOT NULL;
CREATE INDEX IF NOT EXISTS mcp_access_rules_agent_id_idx
    ON mcp_access_rules (agent_id) WHERE agent_id IS NOT NULL;

-- Bootstrap: seed the demo user (Aviral) with a generous daily limit
INSERT INTO mcp_access_rules (user_id, daily_limit, granted_by)
VALUES ('f6743baa-08a6-4b25-9b55-14474a2e258b', 1000, 'bootstrap')
ON CONFLICT DO NOTHING;
