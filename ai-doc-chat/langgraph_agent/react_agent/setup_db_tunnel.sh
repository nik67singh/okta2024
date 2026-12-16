#!/bin/bash
# Script to create SSH tunnel to RDS database using AWS Systems Manager

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}======================================${NC}"
echo -e "${GREEN}AWS SSM Port Forwarding Setup${NC}"
echo -e "${GREEN}======================================${NC}"
echo ""

# Check AWS profile
if [ -z "$AWS_PROFILE" ]; then
    echo -e "${YELLOW}Warning: AWS_PROFILE not set. Using default profile.${NC}"
    export AWS_PROFILE="okta-bt-genai-infra-dev"
fi

echo -e "Using AWS Profile: ${GREEN}$AWS_PROFILE${NC}"
echo ""

# Check if session-manager-plugin is installed
if ! command -v session-manager-plugin &> /dev/null; then
    echo -e "${RED}Error: session-manager-plugin is not installed${NC}"
    echo ""
    echo "Please install it first:"
    echo "  macOS:   brew install --cask session-manager-plugin"
    echo "  Linux:   https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html"
    echo ""
    exit 1
fi

echo -e "${GREEN}✓${NC} Session Manager plugin is installed"

# Check AWS credentials
if ! aws sts get-caller-identity --profile $AWS_PROFILE &> /dev/null; then
    echo -e "${YELLOW}AWS session expired. Logging in...${NC}"
    aws sso login --profile $AWS_PROFILE
fi

echo -e "${GREEN}✓${NC} AWS credentials are valid"
echo ""

# Configuration
DB_HOST="langgraph-config-db.c3wmgeasolxo.us-west-2.rds.amazonaws.com"
DB_PORT="5432"
LOCAL_PORT="${1:-5433}"  # Default to 5433, or use first argument
INSTANCE_ID="i-0266c3f6b956c0efe"  # LangGraph-Application instance

echo -e "${GREEN}Configuration:${NC}"
echo "  Remote DB:    $DB_HOST:$DB_PORT"
echo "  Local Port:   localhost:$LOCAL_PORT"
echo "  Via Instance: $INSTANCE_ID"
echo ""

# Check if port is already in use
if lsof -Pi :$LOCAL_PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo -e "${YELLOW}Warning: Port $LOCAL_PORT is already in use${NC}"
    echo "Please close the other process or use a different port:"
    echo "  $0 <port_number>"
    echo ""
    echo "Current processes using port $LOCAL_PORT:"
    lsof -Pi :$LOCAL_PORT -sTCP:LISTEN
    exit 1
fi

echo -e "${GREEN}Starting port forwarding tunnel...${NC}"
echo -e "${YELLOW}Keep this terminal open while running tests${NC}"
echo ""
echo -e "In another terminal, set these environment variables:"
echo -e "  ${GREEN}export AWS_PROFILE=$AWS_PROFILE${NC}"
echo -e "  ${GREEN}export DB_HOST=localhost${NC}"
echo -e "  ${GREEN}export DB_PORT=$LOCAL_PORT${NC}"
echo ""
echo -e "Press ${RED}Ctrl+C${NC} to stop the tunnel"
echo ""
echo "========================================"
echo ""

# Start the session
aws ssm start-session \
    --target "$INSTANCE_ID" \
    --document-name AWS-StartPortForwardingSessionToRemoteHost \
    --parameters "{\"host\":[\"$DB_HOST\"],\"portNumber\":[\"$DB_PORT\"],\"localPortNumber\":[\"$LOCAL_PORT\"]}" \
    --profile "$AWS_PROFILE"
