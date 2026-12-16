"""Deterministic format compliance evaluator.

Validates output structure: non-empty string answer and valid source types.
No LLM required — pure structural validation.
"""

from __future__ import annotations

from langsmith.evaluation import EvaluationResult
from langsmith.schemas import Example, Run

from tdi_ai_testing.openevals.geval import _ci_get, _OUTPUT_KEYS


def format_compliance(run: Run, example: Example) -> EvaluationResult:
    """Score 1.0 if the agent output has a valid non-empty answer, 0.0 otherwise."""
    outputs = run.outputs or {}
    answer = _ci_get(outputs, _OUTPUT_KEYS)

    if not answer or not answer.strip():
        return EvaluationResult(
            key="format_compliance", score=0.0,
            comment="Answer is missing or empty.",
        )

    sources = outputs.get("sources")
    if sources is not None and not isinstance(sources, list):
        return EvaluationResult(
            key="format_compliance", score=0.0,
            comment=f"Sources field is not a list: {type(sources).__name__}.",
        )

    return EvaluationResult(
        key="format_compliance", score=1.0,
        comment="Valid output format.",
    )
