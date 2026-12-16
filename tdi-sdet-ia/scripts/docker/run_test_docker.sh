#!/bin/bash
# Run tests in Docker with local volume mounts.
#
# The script/args to run are determined in this order:
#   1. Positional arguments passed to this script
#   2. RUN_SCRIPT env var
#   3. Default: bot_tests/external_cs_bot/openevals/run_eval_pipeline.py
#
# Usage:
#   # default — runs run_eval_pipeline.py
#   bash scripts/docker/run_test_docker.sh
#
#   # specific pipeline script
#   bash scripts/docker/run_test_docker.sh \
#     bot_tests/external_cs_bot/openevals/run_eval_pipeline.py
#
#   # pytest (backward-compatible)
#   bash scripts/docker/run_test_docker.sh \
#     -v -s bot_tests/react_agent_v3/test_expense_bot.py \
#     --html="reports/test_report.html"

set -euo pipefail

# ---------------------------------------------------------------------------
# What to run
# ---------------------------------------------------------------------------
if [ $# -gt 0 ]; then
  RUN_ARGS=("$@")
else
  RUN_ARGS=("${RUN_SCRIPT:-bot_tests/external_cs_bot/openevals/run_eval_pipeline.py}")
fi

# ---------------------------------------------------------------------------
# Env vars passed into the container
# ---------------------------------------------------------------------------
cat > /tmp/docker_test.env << 'EOF'
AWS_PROFILE=okta-bt-ia-devprod-cicd
AWS_REGION=us-west-2
SECRET_NAME_LOCATOR=External_CS_DEV_Credentials
EOF

# ---------------------------------------------------------------------------
# Volume mounts
# ---------------------------------------------------------------------------
MOUNTS=(
  -v "$(pwd)/config/.env:/app/config/.env:ro"
  -v "$(pwd)/reports:/app/reports"
  -v "${HOME}/.aws:/root/.aws:ro"
)

# Mount local slackCerts.pem when present (fixes corporate proxy SSL)
if [ -f "$(pwd)/slackCerts.pem" ]; then
  MOUNTS+=(-v "$(pwd)/slackCerts.pem:/app/slackCerts.pem:ro")
  echo "slackCerts.pem → mounted for Slack SSL"
fi

# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
echo "Target: ${RUN_ARGS[*]}"

docker run --rm \
  "${MOUNTS[@]}" \
  --env-file /tmp/docker_test.env \
  tdi-sdet-ia \
  "${RUN_ARGS[@]}"

rm -f /tmp/docker_test.env
