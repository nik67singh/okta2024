"""Download an HR-case experiment's rows + evaluator feedback as JSON.

Policy layer over ``evals.mcp.servicenow.src.langsmith.download``: the only
HR-specific part is the default output directory. Pass ``output_dir`` to write
anywhere else — the mechanism is dataset-agnostic and works on any experiment id.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from langsmith import Client

from evals.mcp.servicenow.src.langsmith.download import download as _shared_download
from evals.mcp.servicenow.hr_case.src.langsmith.config import RESULTS_DIR


def download(
    experiment_id: str,
    output_dir: Path | str | None = None,
    *,
    client: Client | None = None,
    log: Callable[[str], None] = print,
) -> Path:
    """Write ``<output_dir>/<experiment_id>.json``; returns the path written.

    ``output_dir`` defaults to this package's ``results/`` directory, alongside
    the CSV front-end's own output.
    """
    target_dir = Path(output_dir) if output_dir else RESULTS_DIR
    return _shared_download(experiment_id, target_dir, client=client, log=log)
