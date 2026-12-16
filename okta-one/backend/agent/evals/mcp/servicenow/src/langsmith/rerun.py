"""Re-execute the rows that errored out in a prior experiment — generic mechanism.

A row can fail for two very different reasons: the agent got the answer wrong
(a real result — keep it) or the infrastructure broke mid-row (a stale ref_id, an
expired token, an MCP outage — no verdict was ever reached). Only the second kind
is worth re-running, and the evaluators mark it: they return ``score=None`` with
an ``"Agent error — skipping. …"`` comment.

This module finds those rows by feedback comment, re-runs exactly them, and then
builds a third experiment holding the full dataset — every original row, with the
re-run rows swapped in — so the summary and the LangSmith view cover the whole
dataset instead of just the re-run subset.

No case's dataset-name classifier or ``run_eval`` is imported here — callers pass
them in. Policy only. The generic copy/merge mechanism is in the sibling
``experiments.py``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

from langsmith import Client

from evals.mcp.servicenow.src.langsmith.experiments import (
    find_rows_by_feedback_comment,
    merge_experiments,
)
from evals.mcp.servicenow.src.langsmith.examples import load_examples_by_id
from evals.mcp.servicenow.src.langsmith.suite import print_score_table


@dataclass(frozen=True)
class RerunOutcome:
    """What the re-run did. ``passed`` reflects the merged, full-dataset result."""
    matched: int              # rows whose feedback matched a retry trigger
    rerun: int                # rows actually re-executed (after --limit)
    merged_name: str | None
    merged_id: str | None
    passed: bool


def rerun_failed_rows(
    experiment_id: str,
    *,
    eval_context: dict,
    run_eval: Callable,
    is_known_dataset: Callable[[str], bool],
    dataset_kind_label: str,
    thresholds: dict[str, float],
    lower_is_better: frozenset[str] = frozenset(),
    feedback_comments: Sequence[str],
    session_cookie: str | None = None,
    limit: int | None = None,
    concurrency: int | None = None,
    server_url: str | None = None,
    assistant_id: str | None = None,
    max_turns: int | None = None,
    list_only: bool = False,
    client: Client | None = None,
    log: Callable[[str], None] = print,
    log_prefix: str = "[rerun]",
) -> RerunOutcome:
    """Find, re-run, and merge the errored rows of ``experiment_id``.

    ``run_eval`` is the case's own synchronous LangSmith runner (e.g.
    ``langsmith.runner.run_eval``); ``is_known_dataset`` classifies whether a
    dataset name belongs to this case, so a re-run against the wrong case's
    experiment id fails loudly instead of silently misgrading.

    Returns a :class:`RerunOutcome` whose ``passed`` is the merged experiment's
    threshold verdict, or ``True`` when there was nothing to re-run.
    """
    client = client or Client()

    log(f"{log_prefix} Experiment: {experiment_id}")
    log(f"{log_prefix} Matching feedback comments:")
    for comment in feedback_comments:
        log(f"{log_prefix}   - {comment!r}")

    found = find_rows_by_feedback_comment(client, experiment_id, feedback_comments)
    if not found:
        log(f"{log_prefix} No rows with those feedback comments — nothing to re-run.")
        return RerunOutcome(matched=0, rerun=0, merged_name=None, merged_id=None,
                            passed=True)

    by_reason: dict[str, int] = {}
    for match in found.values():
        by_reason[match.comment] = by_reason.get(match.comment, 0) + 1
    for reason, count in sorted(by_reason.items(), key=lambda kv: -kv[1]):
        log(f"{log_prefix} {count} row(s) matched {reason!r}")

    example_ids = list(found)
    if limit is not None and limit < len(example_ids):
        log(f"{log_prefix} --limit {limit}: capping to first {limit} of {len(example_ids)}.")
        example_ids = example_ids[:limit]

    log(f"{log_prefix} {len(example_ids)} example(s) to re-execute:")
    for example_id in example_ids:
        question = str(found[example_id].inputs.get("question") or "")
        preview = (question[:80] + "…") if len(question) > 80 else question
        log(f"{log_prefix}   - {example_id}  {preview}")

    if list_only:
        return RerunOutcome(matched=len(found), rerun=0, merged_name=None,
                             merged_id=None, passed=True)

    examples = load_examples_by_id(example_ids, client=client)
    dataset_name = client.read_dataset(dataset_id=examples[0].dataset_id).name
    log(f"{log_prefix} Source dataset: {dataset_name}")
    if not is_known_dataset(dataset_name):
        raise RuntimeError(
            f"This runner only re-runs {dataset_kind_label} datasets; "
            f"'{dataset_name}' is not one."
        )

    outcome = run_eval(
        dataset_name,
        examples=examples,
        eval_context=eval_context,
        session_cookie=session_cookie,
        concurrency=concurrency,
        server_url=server_url,
        assistant_id=assistant_id,
        max_turns=max_turns,
        client=client,
        log=log,
    )
    print_score_table(
        outcome.scores, thresholds, lower_is_better,
        title="RE-RUN SUBSET SUMMARY",
        note=outcome.note or f"  {outcome.total} re-executed row(s) only — "
                             "the merged summary below covers the full dataset",
    )

    if not outcome.experiment_id:
        log(f"{log_prefix.replace('rerun', 'merge')} Re-run experiment id unavailable — skipping the merge.")
        return RerunOutcome(matched=len(found), rerun=len(examples), merged_name=None,
                             merged_id=None, passed=outcome.passed)

    merged = merge_experiments(client, experiment_id, outcome.experiment_id, log=log)
    merged_pass = print_score_table(
        merged.scores, thresholds, lower_is_better,
        title="MERGED EXPERIMENT SUMMARY",
        note=f"  {merged.kept} carried over + {merged.replaced} re-executed "
             f"= {merged.kept + merged.replaced} row(s) in '{merged.merged_name}'",
    )
    log(f"[merge] View: {merged.url}")

    return RerunOutcome(
        matched=len(found),
        rerun=len(examples),
        merged_name=merged.merged_name,
        merged_id=merged.merged_id,
        passed=merged_pass,
    )
