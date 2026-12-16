"""Combine HR-case split experiments into one scored view.

Thin HR-case binding over the shared mechanism in
``evals.mcp.servicenow.src.langsmith.combine`` — this module supplies HR's own
thresholds, dataset classifier, and log prefix.
"""
from __future__ import annotations

from typing import Callable, Sequence

from langsmith import Client

from evals.mcp.servicenow.src.langsmith.combine import (
    CombineOutcome,
    combine_split_experiments as _shared_combine,
)
from evals.mcp.servicenow.hr_case.src.langsmith.config import (
    LOWER_IS_BETTER,
    PASS_THRESHOLDS,
    is_hr_case_dataset,
)

__all__ = ["CombineOutcome", "combine_split_experiments"]


def combine_split_experiments(
    experiment_ids: Sequence[str],
    *,
    name_prefix: str | None = None,
    client: Client | None = None,
    log: Callable[[str], None] = print,
) -> CombineOutcome:
    return _shared_combine(
        experiment_ids,
        thresholds=PASS_THRESHOLDS,
        lower_is_better=LOWER_IS_BETTER,
        is_known_dataset=is_hr_case_dataset,
        dataset_kind_label="HR-case",
        name_prefix=name_prefix,
        client=client,
        log=log,
        log_prefix="[combine]",
    )
