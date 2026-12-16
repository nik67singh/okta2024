"""Run a case's eval as a LangSmith experiment — generic orchestration.

Thin orchestration: build the target, hand an explicit example list to
``aevaluate``, aggregate the evaluator feedback, return an :class:`EvalOutcome`.
No case's target builder, evaluator tuple, or experiment-naming policy is
imported here — callers pass all of it in.
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass, field
from typing import Callable, Sequence

from langsmith import Client, aevaluate

from evals.mcp.servicenow.src.langsmith.suite import gate


@dataclass(frozen=True)
class EvalOutcome:
    """Result of one experiment.

    ``experiment_id`` is the tracer-session id — the same id
    ``--download-experiment`` and ``--rerun-experiment`` accept. Empty string if
    it could not be resolved (the experiment still exists; only the id lookup
    failed).
    """
    experiment_name: str
    experiment_id: str
    scores: dict[str, list[float]] = field(default_factory=dict)
    agent_errors: int = 0
    total: int = 0
    thresholds: dict[str, float] = field(default_factory=dict)
    lower_is_better: frozenset[str] = frozenset()

    @property
    def passed(self) -> bool:
        """Derived, not stored — cannot go stale against ``scores``."""
        return gate(self.scores, self.thresholds, self.lower_is_better)

    @property
    def note(self) -> str | None:
        """Summary-table note about rows that never got graded."""
        if not self.agent_errors:
            return None
        return (f"  ⚠ {self.agent_errors}/{self.total} example(s) skipped "
                "(agent/infrastructure errors — re-runnable with --rerun-experiment)")


def _aggregate(collected: Sequence) -> tuple[dict[str, list[float]], int]:
    """Fold ``aevaluate`` result rows into ``{key: [scores]}`` plus an error count.

    ``ExperimentResultRow["run"]`` is a ``langsmith.schemas.Run`` pydantic model,
    not a dict — read the attribute rather than assuming ``isinstance(run, dict)``.
    """
    scores: dict[str, list[float]] = {}
    agent_errors = 0

    for row in collected:
        run = row.get("run") if isinstance(row, dict) else getattr(row, "run", None)
        outputs = getattr(run, "outputs", None) or {}
        if outputs.get("_agent_error") or not outputs:
            agent_errors += 1

        results = row.get("evaluation_results", {}) if isinstance(row, dict) else {}
        for result in results.get("results", []) or []:
            if result.score is not None:
                scores.setdefault(result.key, []).append(result.score)

    return scores, agent_errors


async def arun_eval(
    dataset_name: str,
    *,
    examples: Sequence,
    target: Callable,
    evaluators: Sequence[Callable],
    experiment_prefix: str,
    eval_project: str,
    concurrency: int,
    thresholds: dict[str, float],
    lower_is_better: frozenset[str] = frozenset(),
    client: Client | None = None,
    log: Callable[[str], None] = print,
    log_prefix: str = "[eval]",
    suite_label: str = "",
) -> EvalOutcome:
    """Drive ``examples`` through ``target`` and grade them with ``evaluators``."""
    log(f"{log_prefix} Dataset        : {dataset_name}")
    log(f"{log_prefix} Examples       : {len(examples)}")
    log(f"{log_prefix} Experiment     : {experiment_prefix}")
    log(f"{log_prefix} LangSmith proj : {eval_project}")
    if suite_label:
        log(f"{log_prefix} Suite          : {suite_label}")
    log(f"{log_prefix} Evaluators     : {', '.join(fn.__name__ for fn in evaluators)}")
    log(f"{log_prefix} Max concurrency: {concurrency}")
    log("")

    # aevaluate traces into LANGCHAIN_PROJECT; point it at the eval project for
    # the duration so eval traces don't land in the app's project.
    previous_project = os.environ.get("LANGCHAIN_PROJECT")
    os.environ["LANGCHAIN_PROJECT"] = eval_project
    try:
        experiment = await aevaluate(
            target,
            data=list(examples),
            evaluators=list(evaluators),
            experiment_prefix=experiment_prefix,
            max_concurrency=concurrency,
        )
        collected = [row async for row in experiment]
        experiment_name = experiment.experiment_name
    finally:
        if previous_project is None:
            os.environ.pop("LANGCHAIN_PROJECT", None)
        else:
            os.environ["LANGCHAIN_PROJECT"] = previous_project

    scores, agent_errors = _aggregate(collected)

    # Resolve the tracer-session id so callers can feed it straight back to
    # --download-experiment / --rerun-experiment.
    experiment_id = ""
    try:
        experiment_id = str((client or Client()).read_project(
            project_name=experiment_name).id)
    except Exception as exc:  # noqa: BLE001 - non-fatal; the run itself succeeded
        log(f"{log_prefix} Could not resolve experiment id for {experiment_name}: {exc}")

    return EvalOutcome(
        experiment_name=experiment_name,
        experiment_id=experiment_id,
        scores=scores,
        agent_errors=agent_errors,
        total=len(collected),
        thresholds=thresholds,
        lower_is_better=lower_is_better,
    )


def run_eval(dataset_name: str, **kwargs) -> EvalOutcome:
    """Synchronous wrapper around :func:`arun_eval`."""
    return asyncio.run(arun_eval(dataset_name, **kwargs))
