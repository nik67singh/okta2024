#!/usr/bin/env bash
# Detect the two ways this repo's .github/workflows/locust-deploy.yml can go
# stale against tdi-sdet-ia's reusable workflow it calls into:
#   1. the `uses:` ref (branch/tag/SHA) no longer exists upstream
#   2. the `with:` inputs this repo passes no longer match what the reusable
#      workflow's `workflow_call.inputs` actually declares
#
# This is read-only diagnostic — it does not modify the workflow file.
# Requires `gh` authenticated against github.com.
#
# Usage: scripts/check_deploy_workflow_drift.sh

set -uo pipefail
cd "$(dirname "$0")/.."

WORKFLOW_FILE=".github/workflows/locust-deploy.yml"
UPSTREAM_REPO="atko-bt/tdi-sdet-ia"
UPSTREAM_PATH=".github/workflows/locust-deploy.yml"

if [ ! -f "$WORKFLOW_FILE" ]; then
    echo "❌ $WORKFLOW_FILE not found" >&2
    exit 1
fi

if ! command -v gh >/dev/null 2>&1; then
    echo "❌ gh CLI not found — required to check upstream repo state" >&2
    exit 1
fi

if ! gh auth status >/dev/null 2>&1; then
    echo "❌ gh is not authenticated — run 'gh auth login' first" >&2
    exit 1
fi

fail=0

# ---- 1. Does the `uses:` ref still exist? ----------------------------------
uses_line=$(grep -m1 -E '^\s*uses:\s*atko-bt/tdi-sdet-ia' "$WORKFLOW_FILE")
uses_ref=$(echo "$uses_line" | sed -E 's/.*@//' | tr -d '[:space:]')

if [ -z "$uses_ref" ]; then
    echo "⚠️  Could not find a 'uses: atko-bt/tdi-sdet-ia/...@<ref>' line in $WORKFLOW_FILE — skipping ref check"
else
    echo "── Checking uses: ref '@${uses_ref}' ──────────────────────"
    if gh api "repos/${UPSTREAM_REPO}/branches/${uses_ref}" >/dev/null 2>&1; then
        echo "✅ '${uses_ref}' exists as a branch on ${UPSTREAM_REPO}"
        resolved_ref="$uses_ref"
    elif gh api "repos/${UPSTREAM_REPO}/git/refs/tags/${uses_ref}" >/dev/null 2>&1; then
        echo "✅ '${uses_ref}' exists as a tag on ${UPSTREAM_REPO}"
        resolved_ref="$uses_ref"
    else
        echo "❌ '${uses_ref}' does not exist as a branch or tag on ${UPSTREAM_REPO} (likely deleted after merge)."
        echo "   The 'uses:' line will fail to resolve when this workflow runs:"
        echo "   ${uses_line}"
        fail=1
        resolved_ref="master"
        echo "   Falling back to 'master' to still check input drift below."
    fi
fi
echo

# ---- 2. Do the inputs we pass match what the reusable workflow declares? --
echo "── Checking workflow_call.inputs against master ───────────"
upstream_yml=$(gh api "repos/${UPSTREAM_REPO}/contents/${UPSTREAM_PATH}?ref=${resolved_ref:-master}" --jq '.content' 2>/dev/null | base64 -d 2>/dev/null)

if [ -z "$upstream_yml" ]; then
    echo "⚠️  Could not fetch ${UPSTREAM_PATH} from ${UPSTREAM_REPO}@${resolved_ref:-master} — skipping input check"
else
    # Inputs declared under workflow_call: (not workflow_dispatch:) in the upstream file.
    upstream_inputs=$(echo "$upstream_yml" | awk '
        /^on:/ { in_on=1 }
        in_on && /^  workflow_call:/ { in_call=1; next }
        in_on && /^  workflow_dispatch:/ { in_call=0 }
        in_on && /^[a-zA-Z]/ && !/^on:/ { in_on=0; in_call=0 }
        in_call && /^    [a-zA-Z_]+:$/ { next }
        in_call && /^      [a-zA-Z_][a-zA-Z0-9_]*:/ {
            gsub(/^      /, ""); gsub(/:.*/, ""); print
        }
    ' | sort -u)

    # Inputs this repo actually passes in the `with:` block.
    # NOTE: awk here must NOT use \s/\d/\S — macOS's default (bwk) awk treats
    # them as literal characters, not whitespace classes, and silently
    # matches nothing. Use [ \t]/[a-zA-Z_] character classes instead.
    local_inputs=$(awk '
        /^[ \t]*with:/ { in_with=1; next }
        in_with && /^[ \t]*secrets:/ { in_with=0 }
        in_with && /^      [a-zA-Z_][a-zA-Z0-9_]*:/ {
            gsub(/^      /, ""); gsub(/:.*/, ""); print
        }
    ' "$WORKFLOW_FILE" | sort -u)

    only_local=$(comm -23 <(echo "$local_inputs") <(echo "$upstream_inputs"))
    only_upstream=$(comm -13 <(echo "$local_inputs") <(echo "$upstream_inputs"))

    if [ -z "$only_local" ] && [ -z "$only_upstream" ]; then
        echo "✅ Inputs match upstream workflow_call.inputs"
    else
        if [ -n "$only_local" ]; then
            echo "❌ This repo passes inputs the reusable workflow no longer declares:"
            echo "$only_local" | sed 's/^/   - /'
            fail=1
        fi
        if [ -n "$only_upstream" ]; then
            echo "ℹ️  Reusable workflow now declares inputs this repo doesn't pass (may be optional):"
            echo "$only_upstream" | sed 's/^/   - /'
        fi
    fi
fi
echo

if [ "$fail" -ne 0 ]; then
    echo "❌ Drift detected — this deploy workflow will likely fail as configured. Fix before relying on it."
    exit 1
else
    echo "✅ No drift detected."
fi
