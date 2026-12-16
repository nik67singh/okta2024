#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# Point the local MCP tool_server_url to a custom endpoint.
#
# Usage (from backend/agent/):
#   scripts/override_tool_url.sh                          # defaults to http://0.0.0.0:8084/mcp servicenow
#   scripts/override_tool_url.sh http://localhost:9000/mcp
#   scripts/override_tool_url.sh http://0.0.0.0:8084/mcp workday
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

LOCAL_DB_URL="${LOCAL_DB_URL:-postgresql://agent:localdev@localhost:5433/agent}"
MCP_URL="${1:-http://0.0.0.0:8084/mcp}"
TOOL_SERVER_NAME="${2:-servicenow}"

echo "Updating tool_server_url for tool_server_name='$TOOL_SERVER_NAME'"
echo "  New URL: $MCP_URL"
echo "  DB: $LOCAL_DB_URL"
echo ""

psql "$LOCAL_DB_URL" -c "
  UPDATE agent_tools
  SET tool_server_url = '$MCP_URL'
  WHERE tool_server_name = '$TOOL_SERVER_NAME';
"

echo ""
echo "Verifying:"
psql "$LOCAL_DB_URL" -c "
  SELECT tool_server_name, tool_server_url, auth_method
  FROM agent_tools
  WHERE deleted_at IS NULL
  ORDER BY tool_server_name;
"
