"""Shared subprocess helpers for bot test runners."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
from pathlib import Path
from typing import List, Optional


def run_with_log_capture(
    cmd: List[str],
    cwd: str,
    timeout_s: int,
    log_path: Path,
    env: Optional[dict] = None,
) -> int:
    """Run cmd, streaming stdout+stderr live to the console while also teeing it to log_path.

    Returns the process exit code, or 124 if the timeout_s cap is hit (matching the
    conventional timeout exit code already used elsewhere in this module).
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen(
        cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
        start_new_session=True,
    )

    timed_out = False

    def _on_timeout() -> None:
        nonlocal timed_out
        # Only treat this as a timeout if the process is still actually running —
        # otherwise a timer firing in the small window right as a process finishes
        # on time would misreport a passing run as a timeout (exit 124).
        if process.poll() is None:
            timed_out = True
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    timer = threading.Timer(timeout_s, _on_timeout)
    timer.start()
    try:
        with open(log_path, "w", encoding="utf-8") as log_file:
            for line in process.stdout:
                sys.stdout.write(line)
                sys.stdout.flush()
                log_file.write(line)
        process.wait()
    finally:
        timer.cancel()

    return 124 if timed_out else process.returncode
