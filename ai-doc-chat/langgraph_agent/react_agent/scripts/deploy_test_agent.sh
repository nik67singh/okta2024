#!/bin/bash
set -e

# Deploy Test Agent Instance
# This script creates a separate test deployment of the React Agent

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$SCRIPT_DIR/.."

echo "================================================"
echo "React Agent - Test Environment Deployment"
echo "================================================"

# Load test environment variables
if [ -f "$PROJECT_ROOT/config/test.env" ]; then
    echo "✓ Loading test environment configuration..."
    set -a
    source "$PROJECT_ROOT/config/test.env"
    set +a
else
    echo "❌ test.env not found. Please create it first."
    exit 1
fi

# Validate required variables
if [ -z "$DB_HOST" ] || [ -z "$AGENT_GRAPH_ID" ]; then
    echo "❌ Missing required environment variables in test.env"
    exit 1
fi

# Set AWS profile
export AWS_PROFILE=${AWS_PROFILE:-okta-bt-genai-infra-dev}
echo "✓ Using AWS profile: $AWS_PROFILE"

# Verify AWS credentials
echo "✓ Verifying AWS credentials..."
aws sts get-caller-identity --profile $AWS_PROFILE > /dev/null
if [ $? -ne 0 ]; then
    echo "❌ AWS credentials verification failed"
    exit 1
fi

# Get database password from Secrets Manager
echo "✓ Retrieving database credentials..."
DB_PASSWORD=$(aws secretsmanager get-secret-value \
    --secret-id langgraph-test-db-password \
    --query SecretString \
    --output text \
    --profile $AWS_PROFILE)

if [ -z "$DB_PASSWORD" ]; then
    echo "❌ Failed to retrieve database password"
    exit 1
fi

# Construct PostgreSQL URI
POSTGRES_URI="postgresql://${DB_USER}:${DB_PASSWORD}@${DB_HOST}:${DB_PORT}/${DB_NAME}"

# Deploy LangGraph agent
echo "================================================"
echo "Deploying LangGraph Agent to Test Environment"
echo "================================================"
echo "Graph ID: $AGENT_GRAPH_ID"
echo "Database: $DB_HOST"
echo "LangSmith Project: $LANGSMITH_PROJECT"
echo ""

cd "$PROJECT_ROOT"

# Deploy using LangGraph CLI
langgraph deploy \
    --postgres-uri "$POSTGRES_URI" \
    --graph-id "$AGENT_GRAPH_ID" \
    --deployment-name "$AGENT_DEPLOYMENT_NAME" \
    --config-path langgraph.json

if [ $? -eq 0 ]; then
    echo ""
    echo "================================================"
    echo "✅ Test Agent Deployed Successfully!"
    echo "================================================"
    echo ""
    echo "Next steps:"
    echo "1. Note the agent ID from the deployment output"
    echo "2. Update testing/config/environment.py with the new agent ID:"
    echo "   TEST_CONFIG.agent_id = 'YOUR_NEW_AGENT_ID'"
    echo ""
    echo "3. Run tests against test environment:"
    echo "   export TEST_ENV=test"
    echo "   python -m testing.cli load --mode concurrent --num-queries 10"
    echo ""
else
    echo "❌ Deployment failed"
    exit 1
fi
