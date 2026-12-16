#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# Run the LangGraph dev server with a local PostgreSQL database.
#
# This overrides DB_HOST/DB_PORT to point to the local Docker PG and
# sets USE_LOCAL_DB=1 to bypass AWS Secrets Manager for DB credentials.
#
# Usage (from backend/agent/):
#   scripts/local/run_agent_local_db.sh
#
# Prerequisites:
#   - docker compose up -d
#   - psql postgresql://agent:localdev@localhost:5433/agent -f scripts/create_skills_schema.sql
#   - psql postgresql://agent:localdev@localhost:5433/agent -f scripts/local/seed_data.sql
#   - Update tool_server_url as needed (scripts/local/override_tool_url.sh)
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

cd "$AGENT_DIR"

# Source .env for non-DB vars (IDGW, LangSmith, Auth0, etc.)
if [ -f .env ]; then
    set -a
    source .env
    set +a
fi

# Override DB to local
export LOCAL_DB_HOST=${LOCAL_DB_HOST:-localhost}
export LOCAL_DB_PORT=${LOCAL_DB_PORT:-5433}
export LOCAL_DB_USER=${LOCAL_DB_USER:-agent}
export LOCAL_DB_PASS=${LOCAL_DB_PASS:-localdev}
export LOCAL_DB_NAME=${LOCAL_DB_NAME:-agent}

# Skip the AWS Secrets Manager call for DB creds by setting a sentinel.
# The conftest_local_db.py startup hook intercepts this.
export USE_LOCAL_DB=1

echo "════════════════════════════════════════════════════════════"
echo " LangGraph Dev Server — LOCAL DATABASE MODE"
echo "════════════════════════════════════════════════════════════"
echo " DB: postgresql://$LOCAL_DB_USER:****@$LOCAL_DB_HOST:$LOCAL_DB_PORT/$LOCAL_DB_NAME"
echo " MCP: update tool_server_url in local DB as needed"
echo "════════════════════════════════════════════════════════════"
echo ""

exec uv run langgraph dev --config langgraph.json
