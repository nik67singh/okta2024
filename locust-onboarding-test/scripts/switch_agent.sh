#!/usr/bin/env bash
# Point the active ./locust folder + .env.locust at one of the _locust_<name>
# sample dirs (or back to the blank _locust_template), replacing the manual
# copy/edit/revert cycle previously done by hand.
#
# Usage: scripts/switch_agent.sh <name>
#   e.g. scripts/switch_agent.sh okta_one
#        scripts/switch_agent.sh external_cs
#        scripts/switch_agent.sh template     # reset to the blank scaffold

set -euo pipefail
cd "$(dirname "$0")/.."

list_agents() {
    echo "Available agents:"
    for d in _locust_*/; do
        name="${d#_locust_}"
        name="${name%/}"
        [ "$name" = "template" ] && continue
        echo "  - $name"
    done
    echo "  - template   (blank scaffold, resets locust/ to a starting point)"
}

if [ $# -ne 1 ]; then
    echo "Usage: $0 <agent-name>" >&2
    echo >&2
    list_agents >&2
    exit 1
fi

requested="$1"
case "$requested" in
    template|blank|default)
        source_dir="_locust_template"
        ;;
    *)
        source_dir="_locust_${requested}"
        ;;
esac

if [ ! -d "$source_dir" ]; then
    echo "❌ No such agent sample: $source_dir" >&2
    echo >&2
    list_agents >&2
    exit 1
fi

for f in load_profile.yml query_methods.py testdata/load_queries.json; do
    if [ ! -f "$source_dir/$f" ]; then
        echo "❌ $source_dir/$f is missing — sample dir is incomplete" >&2
        exit 1
    fi
done

rm -rf locust/__pycache__
mkdir -p locust/testdata
cp "$source_dir/load_profile.yml" locust/load_profile.yml
cp "$source_dir/query_methods.py" locust/query_methods.py
cp "$source_dir/testdata/load_queries.json" locust/testdata/load_queries.json

agent_name="$requested"
[ "$source_dir" = "_locust_template" ] && agent_name="template"

env_file=".env.locust"
if [ ! -f "$env_file" ]; then
    if [ -f ".env.locust.example" ]; then
        cp .env.locust.example "$env_file"
    else
        echo "❌ Neither .env.locust nor .env.locust.example found — repo checkout looks incomplete" >&2
        exit 1
    fi
fi

sed -i.bak -E \
    -e "s/^AGENT_NAME=.*/AGENT_NAME=${agent_name}/" \
    -e "s/^LOCUST_BASE_DIR=.*/LOCUST_BASE_DIR=locust/" \
    "$env_file"
rm -f "${env_file}.bak"

slug=$( (grep -m1 -E '^\s*slug:' locust/load_profile.yml || true) | sed -E 's/.*slug:\s*//; s/\s*#.*//' | tr -d '\r')
auth_method=$( (grep -m1 -E '^\s*method:' locust/load_profile.yml || true) | sed -E 's/.*method:\s*//; s/\s*#.*//' | tr -d '\r')

echo "✅ Switched active agent → ${agent_name}  (slug: ${slug:-unknown}, auth: ${auth_method:-unknown})"
echo

if command -v tdi-locust >/dev/null 2>&1; then
    echo "Validating..."
    tdi-locust validate
else
    echo "⚠️  tdi-locust not on PATH — skipping validation. Activate your venv first."
fi
