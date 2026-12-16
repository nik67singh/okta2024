#!/usr/bin/env bash
# Regression tests for agents-pipeline-pr-router detect-products-touched logic
# (GitHub Pulls Files fetch, retry, fail-open, product-touched predicate).
# Mirrors in-template bash/python; run after editing agents-pipeline-pr-router.yaml.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

pass=0
fail=0

ok()  { echo "  PASS  $*"; pass=$((pass + 1)); }
bad() { echo "  FAIL  $*"; fail=$((fail + 1)); }

assert_eq() {
  local name="$1" expected="$2" actual="$3"
  if [ "$expected" = "$actual" ]; then ok "$name"; else bad "$name — expected='$expected' actual='$actual'"; fi
}

assert_json_slugs() {
  local name="$1" expected="$2" actual="$3"
  local sorted_exp sorted_act
  sorted_exp=$(echo "$expected" | tr ' ' '\n' | sort | tr '\n' ' ' | sed 's/ $//')
  sorted_act=$(echo "$actual" | jq -r '.[].slug' | sort | tr '\n' ' ' | sed 's/ $//')
  if [ "$sorted_exp" = "$sorted_act" ]; then ok "$name"; else
    bad "$name — expected slugs='$sorted_exp' actual='$sorted_act'"
  fi
}

# okta-one + okta-one-studio shape from sensor products-json
PRODUCTS_JSON='[
  {"slug":"okta-one","repo":"atko-bt/okta-one","ciPath":"","siblingPaths":"Studio"},
  {"slug":"okta-one-studio","repo":"atko-bt/okta-one","ciPath":"Studio","siblingPaths":""}
]'

# Mirrors agents-platform-workflow-templates values.yaml deployIgnorePaths
# (same list injected into push-router + pr-router IGNORE_PATHS).
IGNORE_PATHS='["config/feature-flags/",".github/"]'

MOCK_DIR=""

setup_mock_curl() {
  MOCK_DIR=$(mktemp -d)
  MOCK_STATE="${MOCK_DIR}/state"
  echo "0" > "${MOCK_DIR}/counter"
  cat > "${MOCK_DIR}/curl" << MOCKCURL
#!/usr/bin/env bash
set -uo pipefail
STATE="${MOCK_DIR}/mode"
COUNTER="${MOCK_DIR}/counter"
BODY=""
HEADERS=""
HTTP_CODE=""
MODE=""
URL=""
while [ \$# -gt 0 ]; do
  case "\$1" in
    -o) BODY="\$2"; shift 2 ;;
    -D) HEADERS="\$2"; shift 2 ;;
    -w) shift 2 ;;
    -H|-sS) shift 2 ;;
    --max-time|--connect-timeout) shift 2 ;;
    http://*|https://*) URL="\$1"; shift ;;
    *) shift ;;
  esac
done
ATTEMPT=\$(( \$(cat "\$COUNTER") + 1 ))
echo "\$ATTEMPT" > "\$COUNTER"
MODE=\$(cat "\$STATE")
case "\$MODE" in
  timeout-always)
    exit 28
    ;;
  timeout-then-200)
    if [ "\$ATTEMPT" -lt 3 ]; then exit 28; fi
    HTTP_CODE=200
    printf '[{"filename":"frontend/src/foo.ts"}]' > "\$BODY"
    printf 'HTTP/1.1 200 OK\n' > "\$HEADERS"
    printf '%s' "\$HTTP_CODE"
    exit 0
    ;;
  http-502)
    HTTP_CODE=502
    printf '{"message":"Bad Gateway"}' > "\$BODY"
    printf 'HTTP/1.1 502 Bad Gateway\n' > "\$HEADERS"
    printf '%s' "\$HTTP_CODE"
    exit 0
    ;;
  http-401)
    HTTP_CODE=401
    printf '{"message":"Bad credentials"}' > "\$BODY"
    printf 'HTTP/1.1 401 Unauthorized\n' > "\$HEADERS"
    printf '%s' "\$HTTP_CODE"
    exit 0
    ;;
  http-406)
    HTTP_CODE=406
    printf '{"message":"Not Acceptable"}' > "\$BODY"
    printf 'HTTP/1.1 406 Not Acceptable\n' > "\$HEADERS"
    printf '%s' "\$HTTP_CODE"
    exit 0
    ;;
  page1-then-page2)
    if [ "\$ATTEMPT" -eq 1 ]; then
      HTTP_CODE=200
      printf '[{"filename":"frontend/a.ts"},{"filename":"frontend/b.ts"}]' > "\$BODY"
      printf 'HTTP/1.1 200 OK\nLink: <https://api.github.com/next>; rel="next"\n' > "\$HEADERS"
    else
      HTTP_CODE=200
      printf '[{"filename":"Studio/apps/web/x.ts"}]' > "\$BODY"
      printf 'HTTP/1.1 200 OK\n' > "\$HEADERS"
    fi
    printf '%s' "\$HTTP_CODE"
    exit 0
    ;;
  ok-studio-only)
    HTTP_CODE=200
    printf '[{"filename":"Studio/apps/web/x.ts"}]' > "\$BODY"
    printf 'HTTP/1.1 200 OK\n' > "\$HEADERS"
    printf '%s' "\$HTTP_CODE"
    exit 0
    ;;
  ok-studio-plus-github)
    HTTP_CODE=200
    printf '[{"filename":"Studio/apps/web/x.ts"},{"filename":".github/workflows/studio-web-tests.yml"}]' > "\$BODY"
    printf 'HTTP/1.1 200 OK\n' > "\$HEADERS"
    printf '%s' "\$HTTP_CODE"
    exit 0
    ;;
  ok-github-only)
    HTTP_CODE=200
    printf '[{"filename":".github/workflows/foo.yml"}]' > "\$BODY"
    printf 'HTTP/1.1 200 OK\n' > "\$HEADERS"
    printf '%s' "\$HTTP_CODE"
    exit 0
    ;;
  ok-frontend-only|*)
    HTTP_CODE=200
    printf '[{"filename":"frontend/src/foo.ts"}]' > "\$BODY"
    printf 'HTTP/1.1 200 OK\n' > "\$HEADERS"
    printf '%s' "\$HTTP_CODE"
    exit 0
    ;;
esac
MOCKCURL
  chmod +x "${MOCK_DIR}/curl"
  export MOCK_DIR
  export PATH="${MOCK_DIR}:${PATH}"
}

teardown_mock() {
  if [ -n "$MOCK_DIR" ] && [ -d "$MOCK_DIR" ]; then
    rm -rf "$MOCK_DIR"
  fi
  MOCK_DIR=""
}

# Logic mirrored from agents-pipeline-pr-router.yaml detect-products-touched.
run_detect() {
  local mode="$1"
  local expect_exit="${2:-0}"
  setup_mock_curl
  echo "$mode" > "${MOCK_DIR}/mode"

  local TOKEN="test-token" REPO="atko-bt/okta-one" PR_NUMBER="379"
  local CHANGED="" PAGE=1 PER_PAGE=100 FAIL_OPEN=0
  local HEADERS BODY
  HEADERS=$(mktemp)
  BODY=$(mktemp)
  local OUT="/tmp/products-to-run-test-$$.json"
  local rc=0

  fetch_pull_files_page() {
    local url="$1"
    local attempt max_attempts=4
    local http_code curl_rc
    for attempt in $(seq 1 "$max_attempts"); do
      echo "fetch (attempt ${attempt}/${max_attempts}): ${url}" >&2
      set +e
      http_code=$(curl -sS --max-time 120 --connect-timeout 15 \
        -o "$BODY" -D "$HEADERS" -w "%{http_code}" \
        -H "Authorization: token ${TOKEN}" \
        -H "Accept: application/vnd.github+json" \
        "$url")
      curl_rc=$?
      set -e
      if [ "$curl_rc" -eq 0 ]; then
        printf '%s' "$http_code"
        return 0
      fi
      echo "WARNING: curl failed (exit ${curl_rc}) on attempt ${attempt}/${max_attempts}" >&2
      # No sleep in tests — mock resolves instantly
    done
    printf 'curl-failed:%s' "$curl_rc"
    return 1
  }

  set +e
  while true; do
    local URL="https://api.github.com/repos/${REPO}/pulls/${PR_NUMBER}/files?per_page=${PER_PAGE}&page=${PAGE}"
    local FETCH_RESULT HTTP_CODE

    if ! FETCH_RESULT=$(fetch_pull_files_page "$URL"); then
      if [[ "$FETCH_RESULT" != curl-failed:* ]]; then
        FETCH_RESULT="curl-failed:28"
      fi
    fi

    if [[ "$FETCH_RESULT" == curl-failed:* ]]; then
      FAIL_OPEN=1
      break
    fi
    HTTP_CODE="$FETCH_RESULT"

    if [ "$HTTP_CODE" = "406" ] || [ "$HTTP_CODE" = "422" ]; then
      FAIL_OPEN=1
      break
    fi
    if [ "$HTTP_CODE" != "200" ]; then
      if [[ "$HTTP_CODE" =~ ^5 ]]; then
        FAIL_OPEN=1
        break
      fi
      rc=1
      break
    fi

    if jq -e '.message' "$BODY" >/dev/null 2>&1 && ! jq -e 'type=="array"' "$BODY" >/dev/null 2>&1; then
      local MSG
      MSG=$(jq -r '.message' "$BODY")
      if echo "$MSG" | grep -qiE 'too_large|maximum number of files|diff exceeded'; then
        FAIL_OPEN=1
        break
      fi
      rc=1
      break
    fi

    local COUNT PAGE_FILES
    COUNT=$(jq 'length' "$BODY")
    if [ "$COUNT" = "0" ]; then
      break
    fi

    PAGE_FILES=$(jq -r '.[].filename' "$BODY")
    CHANGED="${CHANGED}${PAGE_FILES}"$'\n'

    if ! grep -qiE 'rel="next"|rel=next' "$HEADERS"; then
      break
    fi

    PAGE=$((PAGE + 1))
    if [ "$PAGE" -gt 30 ]; then
      FAIL_OPEN=1
      break
    fi
  done

  if [ "$rc" -eq 0 ]; then
    # Arg order mirrors production routers: CHANGED, PRODUCTS_JSON, FAIL_OPEN,
    # IGNORE_PATHS — plus OUT path for the test harness.
    python3 - "$CHANGED" "$PRODUCTS_JSON" "$FAIL_OPEN" "$IGNORE_PATHS" "$OUT" << 'PYEOF'
import json, sys
changed_str, products_json, fail_open_str = sys.argv[1], sys.argv[2], sys.argv[3]
ignore_prefixes = json.loads(sys.argv[4]) if len(sys.argv) > 4 else []
out_path = sys.argv[5]
fail_open = fail_open_str == "1"
changed_files = {ln for ln in changed_str.strip().splitlines() if ln.strip()}
# Drop deploy-ignored paths (same as push-router + pr-router).
changed_files = {f for f in changed_files if not any(f.startswith(p) for p in ignore_prefixes)}
products = json.loads(products_json)

def product_touched(product):
    ci_path = (product.get("ciPath") or "").rstrip("/")
    sibling_paths = [s.rstrip("/") for s in (product.get("siblingPaths") or "").split(",") if s.strip()]
    if not changed_files:
        return False
    if ci_path:
        return any(p.startswith(ci_path + "/") for p in changed_files)
    if sibling_paths:
        sibling_prefixes = [sp + "/" for sp in sibling_paths]
        return any(not any(p.startswith(sp) for sp in sibling_prefixes) for p in changed_files)
    return True

to_run = products if fail_open else [p for p in products if product_touched(p)]
with open(out_path, "w") as f:
    json.dump(to_run, f)
PYEOF
  fi
  rm -f "$HEADERS" "$BODY"
  teardown_mock

  # Keep errexit off through return: a function returning non-zero with set -e
  # active aborts the caller even when the caller used `set +e`.
  set +e
  if [ "$rc" -ne "$expect_exit" ]; then
    echo "unexpected exit: rc=$rc expect=$expect_exit" >&2
    return 1
  fi
  if [ "$rc" -eq 0 ]; then
    cat "$OUT"
  fi
  rm -f "$OUT"
  return "$rc"
}

echo "=== pr-router detect-products-touched tests ==="

# FETCH_RESULT must be a bare HTTP code (stdout pollution regression)
setup_mock_curl
echo "ok-frontend-only" > "${MOCK_DIR}/mode"
HEADERS=$(mktemp); BODY=$(mktemp)
fetch_test() {
  local http_code curl_rc
  set +e
  http_code=$(curl -sS --max-time 120 -o "$BODY" -D "$HEADERS" -w "%{http_code}" \
    -H "Authorization: token x" "https://api.github.com/repos/a/b/pulls/1/files")
  curl_rc=$?
  set -e
  printf '%s' "$http_code"
}
RESULT=$( { fetch_test; } 2>/dev/null )
assert_eq "fetch stdout is bare http code" "200" "$RESULT"
rm -f "$HEADERS" "$BODY"
teardown_mock

# Happy path: frontend-only → okta-one only
SLUGS=$(run_detect ok-frontend-only)
assert_json_slugs "frontend-only touches okta-one" "okta-one" "$SLUGS"

# Studio-only path → okta-one-studio only (siblingPaths isolation)
SLUGS=$(run_detect ok-studio-only)
assert_json_slugs "studio-only touches okta-one-studio" "okta-one-studio" "$SLUGS"

# Studio + .github → studio only (.github dropped by deployIgnorePaths)
SLUGS=$(run_detect ok-studio-plus-github)
assert_json_slugs "studio+.github touches okta-one-studio only" "okta-one-studio" "$SLUGS"

# .github-only → no products (GHA is not a product deploy surface)
SLUGS=$(run_detect ok-github-only)
assert_json_slugs "github-only touches no products" "" "$SLUGS"

# Retry then success — stderr shows attempts 1-2 failed, 3 succeeded
set +e
STDERR=$(run_detect timeout-then-200 2>&1 >/dev/null)
set -e
SLUGS=$(run_detect timeout-then-200 2>/dev/null)
assert_json_slugs "curl retry then 200 dispatches okta-one" "okta-one" "$SLUGS"
if echo "$STDERR" | grep -q 'attempt 1/4' && echo "$STDERR" | grep -q 'attempt 3/4'; then
  ok "timeout-then-200 retried before success (attempts 1-2 fail, 3 ok)"
else
  bad "timeout-then-200 missing expected retry attempt logs"
fi

# Curl always timeout → fail-open both products
SLUGS=$(run_detect timeout-always)
assert_json_slugs "curl timeout fail-open all products" "okta-one okta-one-studio" "$SLUGS"

# HTTP 502 → fail-open
SLUGS=$(run_detect http-502)
assert_json_slugs "http 502 fail-open all products" "okta-one okta-one-studio" "$SLUGS"

# HTTP 406 → fail-open
SLUGS=$(run_detect http-406)
assert_json_slugs "http 406 fail-open all products" "okta-one okta-one-studio" "$SLUGS"

# HTTP 401 → hard fail
set +e
run_detect http-401 1 >/dev/null 2>&1
RC=$?
set -e
if [ "$RC" -ne 0 ]; then ok "http 401 hard fail exit non-zero"; else bad "http 401 should exit non-zero"; fi

# Pagination: page1 frontend + page2 Studio → both products
SLUGS=$(run_detect page1-then-page2)
assert_json_slugs "pagination frontend+studio both products" "okta-one okta-one-studio" "$SLUGS"

# Helm template sanity (capture output first — pipefail + grep -q SIGPIPE
# otherwise fails the if even when the pattern matches).
HELM_ALL=$(helm template test k8s/charts/agents-platform-workflow-templates 2>/dev/null) || HELM_ALL=""
if [ -n "$HELM_ALL" ]; then
  ok "helm template agents-platform-workflow-templates renders"
else
  bad "helm template agents-platform-workflow-templates failed"
fi

# Use here-strings (not echo|grep) — pipefail + grep -q SIGPIPE fails the if
# when the producer is still writing a large buffer.
if grep -q 'fetch (attempt.*>&2' <<< "$HELM_ALL"; then
  ok "fetch logs directed to stderr in template"
else
  bad "template missing stderr redirect on fetch attempt logs"
fi

if grep -q "printf '%s' \"\$http_code\"" <<< "$HELM_ALL"; then
  ok "template uses printf for bare http code"
else
  bad "template missing printf http_code stdout fix"
fi

ROUTER_YAML=$(helm template test k8s/charts/agents-platform-workflow-templates -s templates/agents-pipeline-pr-router.yaml 2>/dev/null)
if grep -q 'name: detect-products-touched' <<< "$ROUTER_YAML" && grep -A2 'name: detect-products-touched' <<< "$ROUTER_YAML" | grep -q 'retryStrategy:'; then
  ok "detect-products-touched template has retryStrategy"
else
  bad "detect-products-touched template missing retryStrategy"
fi
if grep -q 'echo "fetch (attempt' <<< "$ROUTER_YAML"; then
  if grep -q 'fetch (attempt.*>&2' <<< "$ROUTER_YAML"; then
    ok "template fetch logs on stderr only"
  else
    bad "template fetch logs may pollute FETCH_RESULT stdout"
  fi
else
  bad "template missing fetch attempt logging"
fi

# deployIgnorePaths (.github/) must be wired into both routers
PUSH_ROUTER_YAML=$(helm template test k8s/charts/agents-platform-workflow-templates -s templates/agents-pipeline-push-router.yaml 2>/dev/null)
if grep -q '\.github/' <<< "$ROUTER_YAML"; then
  ok "pr-router IGNORE_PATHS includes .github/"
else
  bad "pr-router missing .github/ in deployIgnorePaths wiring"
fi
if grep -q '\.github/' <<< "$PUSH_ROUTER_YAML"; then
  ok "push-router IGNORE_PATHS includes .github/"
else
  bad "push-router missing .github/ in deployIgnorePaths wiring"
fi

echo ""
echo "Results: ${pass} passed, ${fail} failed"
[ "$fail" -eq 0 ]
