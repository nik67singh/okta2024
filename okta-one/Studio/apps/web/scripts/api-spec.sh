#!/usr/bin/env sh

set -eu

raw_spec="$(mktemp)"
formatted_spec="$(mktemp)"

cleanup() {
  rm -f "$raw_spec" "$formatted_spec"
}

trap cleanup EXIT

mkdir -p openapi
curl -fsS "${OPENAPI_SPEC_URL:-http://localhost:8000/openapi.json}" -o "$raw_spec"
jq -S . "$raw_spec" > "$formatted_spec"
mv "$formatted_spec" openapi/ai-studio.openapi.json
