"""Re-execute the IT-case rows that errored out in a prior experiment.

Thin IT-case binding over the shared re-run mechanism in
``evals.mcp.servicenow.src.langsmith.rerun`` — this module supplies IT's own
``run_eval``, dataset classifier, thresholds, and default feedback comments.
"""
from __future__ import annotations

from typing import Callable, Sequence

from langsmith import Client

from evals.mcp.servicenow.src.langsmith.rerun import RerunOutcome, rerun_failed_rows as _shared_rerun_failed_rows
from evals.mcp.servicenow.it_case.src.langsmith.runner import run_eval
from evals.mcp.servicenow.it_case.src.langsmith.config import (
    LOWER_IS_BETTER,
    PASS_THRESHOLDS,
    RERUN_FEEDBACKS,
    is_it_case_dataset,
)

__all__ = ["RerunOutcome", "rerun_failed_rows"]


def rerun_failed_rows(
    experiment_id: str,
    *,
    eval_context: dict,
    feedback_comments: Sequence[str] = RERUN_FEEDBACKS,
    session_cookie: str | None = None,
    limit: int | None = None,
    concurrency: int | None = None,
    server_url: str | None = None,
    assistant_id: str | None = None,
    max_turns: int | None = None,
    list_only: bool = False,
    client: Client | None = None,
    log: Callable[[str], None] = print,
) -> RerunOutcome:
    return _shared_rerun_failed_rows(
        experiment_id,
        eval_context=eval_context,
        run_eval=run_eval,
        is_known_dataset=is_it_case_dataset,
        dataset_kind_label="IT-case",
        thresholds=PASS_THRESHOLDS,
        lower_is_better=LOWER_IS_BETTER,
        feedback_comments=feedback_comments,
        session_cookie=session_cookie,
        limit=limit,
        concurrency=concurrency,
        server_url=server_url,
        assistant_id=assistant_id,
        max_turns=max_turns,
        list_only=list_only,
        client=client,
        log=log,
        log_prefix="[rerun]",
    )
