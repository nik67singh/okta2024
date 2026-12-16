#!/usr/bin/env bash
# Upload our eval datasets to the NEW LangSmith env (langsmith.dev.atko.ai).
#
# How: sources docs/newenv.env (gitignored — holds LANGSMITH_ENDPOINT / API key /
# workspace id for the new instance), then runs the normal create.py registry
# upload. create.py uses --skip-agent by default, so this only writes datasets to
# LangSmith — no agent calls. Idempotent (example_id), safe to re-run.
#
# The old env (.env) is untouched — these overrides only apply to this process.
#
# Target env: ENV=dev (default → docs/newenv.env) or ENV=uat (→ docs/newenv.uat.env).
#
# Usage:
#   bash evals/upload_to_newenv.sh                 # dev (default), default dataset list
#   ENV=uat bash evals/upload_to_newenv.sh         # UAT instance
#   DATASETS="kota-positive hitl-evals" ENV=uat bash evals/upload_to_newenv.sh
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$AGENT_DIR"

# ENV=uat → docs/newenv.uat.env ; unset/dev → docs/newenv.env
ENV_FILE="$AGENT_DIR/docs/newenv${ENV:+.$ENV}.env"
[ "${ENV:-}" = "dev" ] && ENV_FILE="$AGENT_DIR/docs/newenv.env"
if [ ! -f "$ENV_FILE" ]; then echo "env file not found: $ENV_FILE"; exit 1; fi
echo "Env file        : $ENV_FILE"
# shellcheck disable=SC1090
source "$ENV_FILE"

DATASETS="${DATASETS:-kota-positive kota-positive-500 pops-semantic-regression expense-positive-regression ambiguous-evals hitl-evals}"

echo "Target endpoint : $LANGSMITH_ENDPOINT"
echo "Target workspace: $LANGSMITH_WORKSPACE_ID"
echo "Datasets        : $DATASETS"
echo

# shellcheck disable=SC2086
./.venv/bin/python -m evals.datasets.create $DATASETS

echo
echo "NOTE: multiturnReference is not in the create.py registry — upload it"
echo "separately (it was built via core helpers from docs/dataset_multi_turn.csv)."
echo "DONE — uploaded to new env."
