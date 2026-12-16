#!/usr/bin/env bash
# Bundle the steps that need to happen, in order, before `tdi-locust combined`:
# AWS SSO login, config validation, and an installed-package-version sanity
# print. Run this instead of re-discovering the same three steps by hand.
#
# Usage: scripts/preflight.sh

set -euo pipefail
cd "$(dirname "$0")/.."

echo "── Step 1: AWS SSO ──────────────────────────────────────────"
bash scripts/aws_sso_login.sh
echo

echo "── Step 2: Validate active load_profile.yml ─────────────────"
if ! command -v tdi-locust >/dev/null 2>&1; then
    echo "❌ tdi-locust not found on PATH. Activate your venv (source .venv/bin/activate) and try again." >&2
    exit 1
fi

if ! tdi-locust validate; then
    echo >&2
    echo "❌ Validation failed. If the error mentions an unrecognized/required field," >&2
    echo "   the active load_profile.yml may have been written against a different" >&2
    echo "   tdi-ai-testing version than what's installed now (see Step 3 below)." >&2
    exit 1
fi
echo

echo "── Step 3: Installed package version ─────────────────────────"
pip show tdi-ai-testing 2>/dev/null | grep -E '^(Name|Version):' || echo "⚠️  tdi-ai-testing not found via pip show"
echo "(If load_profile.yml was written for a different version, unknown-field or"
echo " missing-field errors above are the likely symptom — check with whoever last"
echo " bumped tdi-ai-testing in requirements.txt.)"
echo

agent_name=$(grep -m1 -E '^AGENT_NAME=' .env.locust 2>/dev/null | cut -d= -f2- || echo "unknown")
echo "✅ Preflight passed — active agent: ${agent_name}"
echo "   Next: tdi-locust combined"
