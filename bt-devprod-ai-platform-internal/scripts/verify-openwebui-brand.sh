#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCH_SCRIPT="$SCRIPT_DIR/patch-openwebui-brand.sh"

if [[ ! -x "$PATCH_SCRIPT" ]]; then
  if command -v patch-openwebui-brand.sh >/dev/null 2>&1; then
    PATCH_SCRIPT="$(command -v patch-openwebui-brand.sh)"
  else
    echo "patch-openwebui-brand.sh not found or not executable" >&2
    exit 1
  fi
fi

"$PATCH_SCRIPT" --verify-only "$@"
