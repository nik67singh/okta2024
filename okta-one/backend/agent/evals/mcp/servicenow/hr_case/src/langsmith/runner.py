"""Run the HR-case eval as a LangSmith experiment.

Thin orchestration: build the target, hand an explicit example list to
``aevaluate``, aggregate the evaluator feedback, return an :class:`EvalOutcome`.
The conversation driver, the HITL policy, and the grading all live in
``src/core/`` (``conversation.py``, ``grading.py``). The ``aevaluate``
orchestration itself
(``_aggregate``, the retry-free single-pass run) lives in
``evals.mcp.servicenow.src.langsmith.runner``; this module supplies HR's own
target, evaluators, and thresholds.

No ServiceNow tickets are created: the ``submit_hr_case`` gate is never approved.
See ``src/langsmith_target.py`` for that policy.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

from langsmith import Client

from evals.mcp.servicenow.src.langsmith.runner import (
    EvalOutcome as _SharedEvalOutcome,
    _aggregate,
    arun_eval as _shared_arun_eval,
)
from evals.mcp.servicenow.hr_case.src.langsmith.columns import COLUMN_KEYS
from evals.mcp.servicenow.hr_case.src.langsmith.suite import (
    EVALUATORS,
    SUITE_LABEL,
    with_column_reporters,
)
from evals.mcp.servicenow.hr_case.src.langsmith.target import build_hr_case_target
from evals.mcp.servicenow.hr_case.src.langsmith.config import (
    DEFAULT_CONCURRENCY,
    EVAL_PROJECT,
    LOWER_IS_BETTER,
    PASS_THRESHOLDS,
    experiment_prefix,
)

__all__ = ["EvalOutcome", "arun_eval", "run_eval", "_aggregate"]


@dataclass(frozen=True)
class EvalOutcome(_SharedEvalOutcome):
    thresholds: dict[str, float] = field(default_factory=lambda: dict(PASS_THRESHOLDS))
    lower_is_better: frozenset[str] = LOWER_IS_BETTER


async def arun_eval(
    dataset_name: str,
    *,
    examples: Sequence,
    eval_context: dict,
    session_cookie: str | None = None,
    evaluators: Sequence[Callable] | None = None,
    concurrency: int | None = None,
    server_url: str | None = None,
    assistant_id: str | None = None,
    max_turns: int | None = None,
    client: Client | None = None,
    log: Callable[[str], None] = print,
) -> EvalOutcome:
    """Drive ``examples`` through the HR-case target and grade them."""
    graded = list(evaluators) if evaluators is not None else list(EVALUATORS)
    # The column reporters ride along unconditionally: score=None, no threshold,
    # they only widen the LangSmith table. See columns.py.
    all_evaluators = with_column_reporters(graded)
    concurrency = concurrency or DEFAULT_CONCURRENCY
    prefix = experiment_prefix()

    target = build_hr_case_target(
        eval_context,
        session_cookie=session_cookie,
        server_url=server_url,
        assistant_id=assistant_id,
        max_turns=max_turns,
    )

    log(f"[hr_case] Columns        : {', '.join(COLUMN_KEYS)} (not scored)")

    shared = await _shared_arun_eval(
        dataset_name,
        examples=examples,
        target=target,
        evaluators=all_evaluators,
        experiment_prefix=prefix,
        eval_project=EVAL_PROJECT,
        concurrency=concurrency,
        thresholds=PASS_THRESHOLDS,
        lower_is_better=LOWER_IS_BETTER,
        client=client,
        log=log,
        log_prefix="[hr_case]",
        suite_label=SUITE_LABEL,
    )
    return EvalOutcome(
        experiment_name=shared.experiment_name,
        experiment_id=shared.experiment_id,
        scores=shared.scores,
        agent_errors=shared.agent_errors,
        total=shared.total,
    )


def run_eval(dataset_name: str, **kwargs) -> EvalOutcome:
    """Synchronous wrapper around :func:`arun_eval`."""
    import asyncio
    return asyncio.run(arun_eval(dataset_name, **kwargs))
