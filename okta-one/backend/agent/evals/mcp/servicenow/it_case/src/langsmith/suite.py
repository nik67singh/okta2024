"""The IT-case evaluator suite and its threshold gate.

Four deterministic evaluators, no LLM judge. See ``evaluators.py`` for what
each one grades. The mechanism (selection/filtering, threshold gating,
score-table printing) lives in ``evals.mcp.servicenow.src.langsmith.suite``;
this module only supplies IT's own evaluator tuple, thresholds, and column
reporters.
"""
from __future__ import annotations

from typing import Callable, Sequence

from evals.mcp.servicenow.src.langsmith import suite as _shared
from evals.mcp.servicenow.it_case.src.langsmith.columns import COLUMN_REPORTERS
from evals.mcp.servicenow.it_case.src.langsmith.evaluators import (
    it_case_correct_category,
    it_case_no_hallucination,
    it_case_outcome,
    it_case_prepare_decision,
)
from evals.mcp.servicenow.it_case.src.langsmith.config import LOWER_IS_BETTER, PASS_THRESHOLDS

EVALUATORS: tuple[Callable, ...] = (
    it_case_outcome,
    it_case_prepare_decision,
    it_case_correct_category,
    it_case_no_hallucination,
)

EVALUATOR_NAMES: tuple[str, ...] = tuple(fn.__name__ for fn in EVALUATORS)

SUITE_LABEL = "it case (deterministic — no LLM judge, no incident created)"


def select(only: Sequence[str] | None = None) -> list[Callable]:
    return _shared.select(EVALUATORS, only, suite_label="IT-case")


def with_column_reporters(evaluators: Sequence[Callable]) -> list[Callable]:
    return _shared.with_column_reporters(evaluators, COLUMN_REPORTERS)


def threshold_for(key: str) -> float | None:
    return _shared.threshold_for(key, PASS_THRESHOLDS)


def gate(scores: dict[str, list[float]]) -> bool:
    return _shared.gate(scores, PASS_THRESHOLDS, LOWER_IS_BETTER)


def print_score_table(
    scores: dict[str, list[float]],
    title: str = "IT CASE EVALUATION SUMMARY",
    note: str | None = None,
) -> bool:
    return _shared.print_score_table(
        scores, PASS_THRESHOLDS, LOWER_IS_BETTER, title=title, note=note,
    )
