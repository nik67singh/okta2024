"""Filesystem locations for the IT-case eval package."""
from __future__ import annotations

from evals.mcp.servicenow.src.core.paths import case_dir_for

# .../evals/mcp/servicenow/it_case/
IT_CASE_DIR = case_dir_for(__file__)

# CSV rows for dataset upload.
DATASET_DIR = IT_CASE_DIR / "dataset"

# Downloaded experiments.
RESULTS_DIR = IT_CASE_DIR / "results"
