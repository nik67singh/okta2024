#!/bin/sh

AWS_ACCOUNT_ID=050752611625
AWS_ROLE_NAME=PowerUser
PROFILE_NAME=okta-bt-genai-infra-dev

SSO_START_URL=https://d-92676e4920.awsapps.com/start/#
SSO_REGION=us-west-2
SSO_REGISTRATION_SCOPE=sso:account:access

if [ -z "${AWS_ACCOUNT_ID}" ]; then
    echo "Please set your AWS_ACCOUNT_ID for okta-bt-genai-infra-dev"
fi

# Set aws config for SSO
echo "Setting aws config SSO for AWS Profile $PROFILE_NAME"
aws configure set sso_account_id "$AWS_ACCOUNT_ID" --profile $PROFILE_NAME &&
aws configure set sso_role_name "$AWS_ROLE_NAME" --profile $PROFILE_NAME &&
aws configure set sso_start_url "$SSO_START_URL" --profile $PROFILE_NAME &&
aws configure set sso_region "$SSO_REGION" --profile $PROFILE_NAME &&
aws configure set sso_registration_scopes "$SSO_REGISTRATION_SCOPE" --profile $PROFILE_NAME &&
aws configure set output "json" --profile $PROFILE_NAME

# Login to aws sso, approve prompt in browser
echo "SSO Login to bt-aws. Please click Allow to SSO in browser prompt."
aws sso logout --profile $PROFILE_NAME
aws sso login --profile $PROFILE_NAME

# Check if langgraph dev server is running
if curl -s http://localhost:8123/health >/dev/null 2>&1; then
    echo "LangGraph dev server is already running."
else
    echo "Starting LangGraph dev server in background..."
    nohup langgraph dev > langgraph_dev.log 2>&1 &
    echo "Waiting for LangGraph dev server to become healthy..."
    until curl -s http://localhost:8123/health >/dev/null 2>&1; do
        sleep 2
    done
    echo "LangGraph dev server is now running."
fi

