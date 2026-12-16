#!/usr/bin/env bash
# Run the "usual" offline eval suite against the deployed agent, one dataset at
# a time, and print each dataset's pass/fail summary.
#
# Prereqs (see evals/HITL_EVAL_DESIGN.md / the eval runbook):
#   1. VPN on.
#   2. Okta token fresh:
#        ./.venv/bin/python -c "from evals.auth import ensure_auth_token; ensure_auth_token(force_login=True)"
#   3. AWS SSO (Bedrock judge + Titan embeddings): aws sso login --profile okta-bt-genai-infra-dev
#   4. LangSmith open/logged-in in the browser (otherwise the /api info call 302s →
#      "Failed to get info … JSONDecodeError" and every dataset errors out).
#
# Usage:
#   bash evals/run_usual_evals.sh                 # old/.env LangSmith
#   LANGSMITH_ENV=dev bash evals/run_usual_evals.sh   # new dev LangSmith
#   LANGSMITH_ENV=uat bash evals/run_usual_evals.sh   # new uat LangSmith
set -uo pipefail

# Resolve the agent dir from this script's location (evals/ → agent/).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$AGENT_DIR"

# Optional LangSmith env selection (datasets + experiment results land here).
# Unset → old instance via .env. dev/uat → the new-env creds files.
# case "${LANGSMITH_ENV:-dev}" in
#   dev) source docs/newenv.env;     export LANGCHAIN_ENDPOINT="$LANGSMITH_ENDPOINT" ;;
#   uat) source docs/newenv.uat.env; export LANGCHAIN_ENDPOINT="$LANGSMITH_ENDPOINT" ;;
# esac

export AWS_PROFILE="${AWS_PROFILE:-okta-bt-genai-infra-dev}"
export EVAL_LLM_JUDGE_CAP="${EVAL_LLM_JUDGE_CAP:-500}"   # judge every example (datasets are <500)
CONCURRENCY="${CONCURRENCY:-10}"

DATASETS=(
  kota-golden-v2
  pops-golden-v5
  expense-positive-regression
  # ambiguous-evals
  # mixHITLDataset
)

echo "LangSmith env: ${LANGSMITH_ENV:-dev} -> ${LANGSMITH_ENDPOINT:-default}"
for ds in "${DATASETS[@]}"; do
  # Auto-approve HITL pauses (ask_user / tool_approval) for the answer/quality
  # datasets so the agent yields a real answer instead of an empty paused one —
  # but NOT for ambiguous-evals, where the clarification pause IS the behavior.
  approve=""
  [ "$ds" != "ambiguous-evals" ] && approve="--auto-approve"
  echo "############################## $ds $approve ##############################"
  ./.venv/bin/python -m evals.run_local --api --dataset "$ds" --concurrency "$CONCURRENCY" $approve --session-cookie "$EVAL_SESSION_COOKIE"
done
echo "ALL USUAL EVALS DONE"
