"""Filesystem locations for the HR-case eval package.

These live in ``core`` rather than in whichever module happened to define them
first. ``RESULTS_DIR`` used to sit in ``offline/checkpoint.py``, which meant the
LangSmith config imported from the CSV front-end just to learn where to write a
JSON file.
"""
from __future__ import annotations

from evals.mcp.servicenow.src.core.paths import case_dir_for

# .../evals/mcp/servicenow/hr_case/
HR_CASE_DIR = case_dir_for(__file__)

# CSV rows, and the source the LangSmith datasets are uploaded from.
DATASET_DIR = HR_CASE_DIR / "dataset"

# Downloaded experiments and generated analyses.
RESULTS_DIR = HR_CASE_DIR / "results"

# The local run log. Separate from RESULTS_DIR because it is *input* to later
# commands (`--list-runs`, `--merge-experiments last:N`) rather than the output
# of a finished one, and because `results/` is routinely cleared out.
LOGS_DIR = HR_CASE_DIR / "logs"
