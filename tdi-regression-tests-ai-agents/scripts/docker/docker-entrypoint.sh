#!/bin/bash
set -euo pipefail

# Default target when invoked with no arguments — this is how ArgoCD's
# post-sync hook runs the image (it sets TEST_ENV and nothing else).
# The default script is derived from the suite baked into the image at build
# time (BOT_SUITE, e.g. okta_one / external_cs). RUN_SCRIPT overrides it
# entirely without rebuilding.
BOT_SUITE="${BOT_SUITE:-okta_one}"
DEFAULT_SCRIPT="bot_tests/${BOT_SUITE}/run_argo_pipeline_tests.py"

if [ $# -eq 0 ]; then
  # No args: run the ArgoCD gate orchestrator
  exec python "${RUN_SCRIPT:-$DEFAULT_SCRIPT}"
elif [[ "$1" == *.py ]]; then
  # .py arg: run with python
  exec python "$@"
else
  # Anything else: treat as pytest args
  exec pytest "$@"
fi
