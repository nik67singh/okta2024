"""Download an experiment's rows + evaluator feedback as JSON — generic mechanism.

Thin re-export of ``experiments.download_experiment`` with a required
``output_dir`` — where results land is a per-case decision, so there is no
default here. Each case's own ``langsmith/download.py`` supplies its
``RESULTS_DIR`` default.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from langsmith import Client

from evals.mcp.servicenow.src.langsmith.experiments import download_experiment


def download(
    experiment_id: str,
    output_dir: Path | str,
    *,
    client: Client | None = None,
    log: Callable[[str], None] = print,
) -> Path:
    """Write ``<output_dir>/<experiment_id>.json``; returns the path written."""
    return download_experiment(
        client or Client(), experiment_id, Path(output_dir), log=log,
    )
