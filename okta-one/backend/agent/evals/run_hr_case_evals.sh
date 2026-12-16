#!/usr/bin/env bash
# Run the ServiceNow HR-case creation eval against the deployed agent, one
# dataset at a time, and print each dataset's pass/fail summary. Same shape as
# evals/run_usual_evals.sh — add or uncomment a name in DATASETS below.
#
# Results land in LangSmith as an experiment (per-example scores + the driven
# transcript). The agent's own trace lives in the *deployment's* LangSmith
# project, not the experiment's — use the `thread_id` output on each row to jump
# to it.
#
# No ServiceNow tickets are created. What's graded is prepare_hr_case's decision
# (ungated, so its status + form_id are readable directly); the submit_hr_case
# HITL gate is always REJECTED. See the package README for the details.
#
# Still smoke a single row first to confirm auth, ref_id and the MCP tool work
# before spending a full run:  LIMIT=1 bash evals/run_hr_case_evals.sh
#
# Prereqs:
#   1. VPN on.
#   2. Okta token fresh:
#        ./.venv/bin/python -c "from evals.auth import ensure_auth_token; ensure_auth_token(force_login=True)"
#   3. AWS SSO (Bedrock filling agent): aws sso login --profile okta-bt-genai-infra-dev
#   4. LangSmith open/logged-in in the browser (otherwise the /api info call 302s →
#      "Failed to get info … JSONDecodeError" and every dataset errors out).
#   5. EVAL_SESSION_COOKIE exported — the okta1_session cookie value (DevTools →
#      Application/Storage → Cookies). Supplies the real user_id + a fresh ref_id
#      via /auth/me, and keeps ref_id auto-refreshing so multi-hour runs don't go
#      stale after ~15 min.
#   6. Datasets uploaded once (idempotent, safe to re-run):
#        ./.venv/bin/python -m evals.datasets.create hr-case-test hr-case-train
#
# Usage:
#   bash evals/run_hr_case_evals.sh                        # DATASETS below
#   LIMIT=1 bash evals/run_hr_case_evals.sh                # single-row smoke run
#   CONCURRENCY=2 bash evals/run_hr_case_evals.sh          # gentler on ServiceNow
#   HR_CASE_SERVER_URL=https://<host> bash evals/run_hr_case_evals.sh
set -uo pipefail

# Resolve the agent dir from this script's location (evals/ → agent/).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$AGENT_DIR"

export AWS_PROFILE="${AWS_PROFILE:-okta-bt-genai-infra-dev}"
# HR-case grading is fully deterministic (expected_status + expected_ids) — no
# LLM judge runs, so no Bedrock judge cost regardless of this value.
export EVAL_LLM_JUDGE_CAP="${EVAL_LLM_JUDGE_CAP:-0}"
CONCURRENCY="${CONCURRENCY:-4}"

# Max conversation turns per row before a row is graded max_turns_exceeded.
export HR_CASE_MAX_TURNS="${HR_CASE_MAX_TURNS:-8}"

DATASETS=(
  hr-case-test
  # hr-case-train
)

if [ -z "${EVAL_SESSION_COOKIE:-}" ]; then
  # Not just a convenience: a stale ref_id makes prepare_hr_case error, and those
  # rows are reported ERROR (skipped, not scored) — so the run measures nothing.
  echo "EVAL_SESSION_COOKIE is not set."
  echo "Without it the eval falls back to TEST_USER_ID/TEST_REF_ID, ref_id"
  echo "auto-refresh is off, and a stale ref_id fails every ServiceNow call."
  echo "Export the okta1_session cookie value and re-run."
  exit 2
fi

LIMIT_ARG=""
[ -n "${LIMIT:-}" ] && LIMIT_ARG="--limit $LIMIT"

echo "Agent dir  : $AGENT_DIR"
echo "Server     : ${HR_CASE_SERVER_URL:-${LANGGRAPH_DEV_URL:-${LANGGRAPH_URL:-http://localhost:2024}}}"
echo "Concurrency: $CONCURRENCY"
echo "Datasets   : ${DATASETS[*]}"
[ -n "$LIMIT_ARG" ] && echo "Limit      : $LIMIT (smoke run)"

failed=0
for ds in "${DATASETS[@]}"; do
  echo "############################## $ds $LIMIT_ARG ##############################"
  # No --api: the HR case target drives the LangGraph server directly over the
  # SDK (it needs the HITL approve/reject handshake and a ref_id for the
  # ServiceNow MCP tools). The cookie is for user context + ref_id refresh.
  # shellcheck disable=SC2086
  ./.venv/bin/python -m evals.run_local --dataset "$ds" \
    --concurrency "$CONCURRENCY" $LIMIT_ARG \
    --session-cookie "$EVAL_SESSION_COOKIE" || failed=1
done

echo "ALL HR CASE EVALS DONE"
exit "$failed"
