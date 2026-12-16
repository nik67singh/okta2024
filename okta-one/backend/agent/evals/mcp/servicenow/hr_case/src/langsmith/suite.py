"""The HR-case evaluator suite and its threshold gate.

Four deterministic evaluators, no LLM judge, so ``EVAL_LLM_JUDGE_CAP`` does not
apply and there is nothing to cap or sample. See
``evaluators.py`` for what each one grades.

The mechanism (selection/filtering, the two silent-pass-bug fixes, threshold
gating, score-table printing) lives in
``evals.mcp.servicenow.src.langsmith.suite``; this module only supplies HR's
own evaluator tuple, thresholds, and column reporters.

The non-graded diagnostic columns (``final_status`` / ``output_form_name``) live in
``columns.py`` and are bolted on by :func:`with_column_reporters`, not by
:func:`select` — they have no threshold and must not be filtered away by
``--evaluators``.
"""
from __future__ import annotations

from typing import Callable, Sequence

from evals.mcp.servicenow.src.langsmith import suite as _shared
from evals.mcp.servicenow.hr_case.src.langsmith.columns import COLUMN_REPORTERS
from evals.mcp.servicenow.hr_case.src.langsmith.evaluators import (
    hr_case_correct_category,
    hr_case_no_hallucination,
    hr_case_outcome,
    hr_case_prepare_decision,
)
from evals.mcp.servicenow.hr_case.src.langsmith.config import LOWER_IS_BETTER, PASS_THRESHOLDS

EVALUATORS: tuple[Callable, ...] = (
    hr_case_outcome,
    hr_case_prepare_decision,
    hr_case_correct_category,
    hr_case_no_hallucination,
)

EVALUATOR_NAMES: tuple[str, ...] = tuple(fn.__name__ for fn in EVALUATORS)

SUITE_LABEL = "hr case (deterministic — no LLM judge, no ticket created)"


def select(only: Sequence[str] | None = None) -> list[Callable]:
    return _shared.select(EVALUATORS, only, suite_label="HR-case")


def with_column_reporters(evaluators: Sequence[Callable]) -> list[Callable]:
    return _shared.with_column_reporters(evaluators, COLUMN_REPORTERS)


def threshold_for(key: str) -> float | None:
    return _shared.threshold_for(key, PASS_THRESHOLDS)


def gate(scores: dict[str, list[float]]) -> bool:
    return _shared.gate(scores, PASS_THRESHOLDS, LOWER_IS_BETTER)


def print_score_table(
    scores: dict[str, list[float]],
    title: str = "HR CASE EVALUATION SUMMARY",
    note: str | None = None,
) -> bool:
    return _shared.print_score_table(
        scores, PASS_THRESHOLDS, LOWER_IS_BETTER, title=title, note=note,
    )
