#!/bin/bash
set -euo pipefail

DEFAULT_SCRIPT="bot_tests/external_cs_bot/openevals/run_eval_pipeline.py"

if [ $# -eq 0 ]; then
  # No args: run default pipeline (RUN_SCRIPT env var overrides)
  exec python "${RUN_SCRIPT:-$DEFAULT_SCRIPT}"
elif [[ "$1" == *.py ]]; then
  # .py arg: run with python
  exec python "$@"
else
  # Anything else: run with pytest
  exec pytest "$@"
fi
