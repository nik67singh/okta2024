#!/usr/bin/env bash
# =============================================================================
# sandbox-e2e.sh — End-to-end test for the okta-one sandbox pipeline.
#
# Tests the full create → update → destroy lifecycle:
#   1. Label PR with needs-sandbox → wait for "Sandbox ready" comment → verify URL
#   2. Push empty commit → wait for "Sandbox updated" comment → verify URL
#   3. Remove label → wait for "Sandbox destroyed" comment → verify URL is gone
#
# Usage:
#   ./tests/sandbox-e2e.sh --pr <number>
#   ./tests/sandbox-e2e.sh --pr <number> --skip-update   # skip the commit push test
#   ./tests/sandbox-e2e.sh --pr <number> --timeout 900   # override poll timeout (seconds)
#
# Requirements:
#   - gh CLI authenticated with write access to atko-bt/okta-one
#   - curl
#   - The PR must be open (it will have needs-sandbox added/removed during the test)
# =============================================================================
set -euo pipefail

REPO="atko-bt/okta-one"
SANDBOX_LABEL="needs-sandbox"
POLL_INTERVAL=15
TIMEOUT=900
PR_NUMBER=""
SKIP_UPDATE=false

# ---- argument parsing -------------------------------------------------------
while [[ $# -gt 0 ]]; do
  case "$1" in
    --pr)        PR_NUMBER="$2"; shift 2 ;;
    --timeout)   TIMEOUT="$2";   shift 2 ;;
    --skip-update) SKIP_UPDATE=true; shift ;;
    *) echo "Unknown argument: $1"; exit 1 ;;
  esac
done

if [ -z "$PR_NUMBER" ]; then
  echo "ERROR: --pr <number> is required"
  echo "Usage: $0 --pr <number> [--timeout <seconds>] [--skip-update]"
  exit 1
fi

SANDBOX_URL="https://pr-${PR_NUMBER}.dev.atko.ai"
PASS=0
FAIL=0

# ---- helpers ----------------------------------------------------------------
log()  { echo "[$(date '+%H:%M:%S')] $*"; }
pass() { log "✅ PASS: $*"; PASS=$((PASS + 1)); }
fail() { log "❌ FAIL: $*"; FAIL=$((FAIL + 1)); }

# Poll PR comments posted after $TEST_START_TIME until the expected substring
# appears or timeout is reached. Returns 0 on match, 1 on timeout.
wait_for_comment() {
  local expected="$1"
  local elapsed=0
  log "Waiting for comment containing \"${expected}\" (timeout: ${TIMEOUT}s)..."
  while [ $elapsed -lt $TIMEOUT ]; do
    if gh api "repos/${REPO}/issues/${PR_NUMBER}/comments" \
        --jq "[.[] | select(.created_at >= \"${TEST_START_TIME}\")] | .[].body" 2>/dev/null \
        | grep -q "$expected"; then
      return 0
    fi
    sleep $POLL_INTERVAL
    elapsed=$((elapsed + POLL_INTERVAL))
    log "  still waiting... (${elapsed}s / ${TIMEOUT}s)"
  done
  return 1
}

# Check HTTP status of the sandbox URL.
check_url() {
  local expected_status="$1"
  local status
  status=$(curl -s -o /dev/null -w "%{http_code}" -L --max-time 15 "$SANDBOX_URL" 2>/dev/null || echo "000")
  echo "$status"
}

# ---- pre-flight -------------------------------------------------------------
log "Starting sandbox e2e test for PR #${PR_NUMBER} (${SANDBOX_URL})"
log "Repo: ${REPO} | Timeout: ${TIMEOUT}s | Skip update: ${SKIP_UPDATE}"
echo ""

# Verify PR exists and is open
PR_STATE=$(gh api "repos/${REPO}/pulls/${PR_NUMBER}" --jq '.state' 2>/dev/null || echo "not_found")
if [ "$PR_STATE" != "open" ]; then
  echo "ERROR: PR #${PR_NUMBER} is not open (state: ${PR_STATE})"
  exit 1
fi
log "PR #${PR_NUMBER} is open ✓"

# Remove label if it already exists (clean slate)
if gh api "repos/${REPO}/issues/${PR_NUMBER}/labels" --jq '.[].name' | grep -q "^${SANDBOX_LABEL}$"; then
  log "Removing existing ${SANDBOX_LABEL} label for clean slate..."
  gh api -X DELETE "repos/${REPO}/issues/${PR_NUMBER}/labels/${SANDBOX_LABEL}" > /dev/null 2>&1 || true
  sleep 10
fi

# ============================================================================
# TEST 1: CREATE
# ============================================================================
echo ""
log "=== TEST 1: CREATE ==="
TEST_START_TIME=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
log "Test start time: ${TEST_START_TIME}"
log "Adding label: ${SANDBOX_LABEL}"
gh issue edit "$PR_NUMBER" --repo "$REPO" --add-label "$SANDBOX_LABEL"

if wait_for_comment "Sandbox ready" "Sandbox ready comment"; then
  pass "Sandbox ready comment appeared"
else
  fail "Sandbox ready comment did not appear within ${TIMEOUT}s"
fi

# Give a few seconds for DNS/routing to stabilize
sleep 5
HTTP_STATUS=$(check_url "200")
if [ "$HTTP_STATUS" = "200" ]; then
  pass "URL ${SANDBOX_URL} returned HTTP 200"
else
  fail "URL ${SANDBOX_URL} returned HTTP ${HTTP_STATUS} (expected 200)"
fi

# ============================================================================
# TEST 2: UPDATE (optional)
# ============================================================================
if [ "$SKIP_UPDATE" = "false" ]; then
  echo ""
  log "=== TEST 2: UPDATE ==="

  # Get the PR's head branch
  PR_BRANCH=$(gh api "repos/${REPO}/pulls/${PR_NUMBER}" --jq '.head.ref')
  TEST_START_TIME=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
  log "Pushing empty commit to branch: ${PR_BRANCH}"

  # Clone to a temp dir, push an empty commit, clean up
  TMP_DIR=$(mktemp -d)
  trap "rm -rf $TMP_DIR" EXIT
  gh repo clone "$REPO" "$TMP_DIR" -- --quiet --branch "$PR_BRANCH" --depth 1
  cd "$TMP_DIR"
  git config user.email "sandbox-e2e-test@atko.ai"
  git config user.name "Sandbox E2E Test"
  git commit --allow-empty -m "chore: sandbox e2e test trigger [skip ci]"
  git push origin "$PR_BRANCH" --quiet
  cd - > /dev/null

  if wait_for_comment "Sandbox updated" "Sandbox updated comment"; then
    pass "Sandbox updated comment appeared"
  else
    fail "Sandbox updated comment did not appear within ${TIMEOUT}s"
  fi

  HTTP_STATUS=$(check_url "200")
  if [ "$HTTP_STATUS" = "200" ]; then
    pass "URL ${SANDBOX_URL} still returns HTTP 200 after update"
  else
    fail "URL ${SANDBOX_URL} returned HTTP ${HTTP_STATUS} after update (expected 200)"
  fi
fi

# ============================================================================
# TEST 3: DESTROY
# ============================================================================
echo ""
log "=== TEST 3: DESTROY ==="
TEST_START_TIME=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
log "Removing label: ${SANDBOX_LABEL}"
gh api -X DELETE "repos/${REPO}/issues/${PR_NUMBER}/labels/${SANDBOX_LABEL}" > /dev/null

if wait_for_comment "Sandbox pr-${PR_NUMBER} destroyed" "Sandbox destroyed comment"; then
  pass "Sandbox destroyed comment appeared"
else
  fail "Sandbox destroyed comment did not appear within ${TIMEOUT}s"
fi

# Give ArgoCD a moment to finish cascade-deleting the namespace
sleep 10
HTTP_STATUS=$(check_url "404")
if [ "$HTTP_STATUS" = "000" ] || [ "$HTTP_STATUS" = "404" ] || [ "$HTTP_STATUS" = "503" ]; then
  pass "URL ${SANDBOX_URL} is no longer reachable (HTTP ${HTTP_STATUS})"
else
  fail "URL ${SANDBOX_URL} still reachable with HTTP ${HTTP_STATUS} after destroy"
fi

# ============================================================================
# SUMMARY
# ============================================================================
echo ""
echo "========================================"
echo "  E2E Test Results: PR #${PR_NUMBER}"
echo "========================================"
echo "  PASSED: ${PASS}"
echo "  FAILED: ${FAIL}"
echo "========================================"

if [ "$FAIL" -gt 0 ]; then
  exit 1
fi
