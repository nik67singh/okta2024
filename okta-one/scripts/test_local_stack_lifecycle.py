"""Regression tests for native local-stack process lifecycle."""

import json
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_local_restart_stops_stack_before_starting() -> None:
    package = json.loads((ROOT / "package.json").read_text())

    assert package["scripts"]["dev:local:stop"] == "bash scripts/stop-local.sh"
    assert package["scripts"]["dev:local:restart"] == (
        "npm run dev:local:stop && npm run dev:local"
    )


def test_dev_script_retains_exit_trap_for_log_cleanup() -> None:
    script = (ROOT / "scripts/dev-local.sh").read_text()

    assert 'bash "$SCRIPTS_DIR/stop-local.sh" --host-only' in script
    assert "trap cleanup_local_logs EXIT INT TERM" in script
    assert "exec env" not in script