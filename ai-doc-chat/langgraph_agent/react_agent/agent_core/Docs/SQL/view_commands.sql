-- Agent Configuration View (Updated with JSONB mcp_config and prompt support)
-- This view consolidates agent, tool, LLM, and Kendra configurations
-- Uses CTEs to pre-aggregate data and ensure exactly ONE row per agent

DROP VIEW IF EXISTS agent_config_view;

CREATE OR REPLACE VIEW agent_config_view AS
WITH agent_tools AS (
    -- One row per (agent, mcp_server_name) with all tool names aggregated
    SELECT
        atc.agent_id,
        t.mcp_server_name,
        MAX(t.mcp_url) AS mcp_url,
        MAX(t.aws_secret_name) AS aws_secret_name,
        MAX(t.tool_prompt) AS tool_prompt,
        MAX(t.sub_agent_prompt) AS sub_agent_prompt,
        array_agg(DISTINCT atc.tool_name ORDER BY atc.tool_name) AS mcp_tool_names
    FROM agenttoolconfig atc
    INNER JOIN tool t ON atc.tool_id = t.tool_id
    WHERE NOT t.is_deleted
        AND t.mcp_server_name IS NOT NULL
    GROUP BY atc.agent_id, t.mcp_server_name
),
agent_tool_per_agent AS (
    -- Pre-aggregate per agent to avoid row explosion when joining other tables
    SELECT
        agent_id,
        jsonb_object_agg(
            mcp_server_name,
            jsonb_build_object(
                'mcp_tool_names', to_jsonb(mcp_tool_names),
                'mcp_server_url', mcp_url,
                'aws_secret_name', COALESCE(aws_secret_name, '')
            )
            ORDER BY mcp_server_name
        ) AS mcp_config,
        jsonb_object_agg(mcp_server_name, to_jsonb(tool_prompt))
            FILTER (WHERE tool_prompt IS NOT NULL) AS tool_prompt,
        jsonb_object_agg(mcp_server_name, to_jsonb(sub_agent_prompt))
            FILTER (WHERE sub_agent_prompt IS NOT NULL) AS subagent_prompt
    FROM agent_tools
    GROUP BY agent_id
)
SELECT
    a.agent_id,
    a.agent_name,
    a.is_fga,
    a.question_prompt,
    EXISTS (SELECT 1 FROM agent_tools at WHERE at.agent_id = a.agent_id) AS is_tool,
    (a.collection_id IS NOT NULL) AS is_kendra,
    MAX(ki.kendra_index_id) AS kendra_index_id,
    string_agg(DISTINCT kds.kendra_datasource_id, ',' ORDER BY kds.kendra_datasource_id) AS kendra_datasource_ids_list,
    COALESCE(atpa.mcp_config, '{}'::jsonb) AS mcp_config,
    -- LLM configs aggregated as JSONB (matches mcp_config format)
    (
        SELECT jsonb_object_agg(
            alc2.type,
            jsonb_build_object(
                'model', alc2.model_name,
                'prompt', alc2.prompt,
                'model_config', jsonb_build_object('model', alc2.model_name) || COALESCE(alc2.model_config::jsonb, '{}'::jsonb)
            )
        )
        FROM agentllmconfig alc2
        WHERE alc2.agent_id = a.agent_id
    ) AS llm_configs_json,
    COALESCE(atpa.tool_prompt, '{}'::jsonb) AS tool_prompt,
    COALESCE(atpa.subagent_prompt, '{}'::jsonb) AS subagent_prompt
FROM agent a
LEFT JOIN documentcollections dc ON dc.collection_id = a.collection_id
LEFT JOIN kendraindex ki ON ki.collection_id = dc.collection_id
LEFT JOIN kendradatasources kds ON kds.mapping_id = ki.mapping_id
LEFT JOIN agent_tool_per_agent atpa ON atpa.agent_id = a.agent_id
GROUP BY
    a.agent_id, a.agent_name, a.is_fga, a.collection_id,
    atpa.mcp_config, atpa.tool_prompt, atpa.subagent_prompt;

-- Grant permissions
ALTER VIEW agent_config_view OWNER TO postgres;

COMMENT ON VIEW agent_config_view IS 'Consolidated agent configuration with MCP tools, LLM configs, and Kendra datasources. Returns exactly one row per agent.';