"""Deterministic response quality evaluator.

Scores 0.0 if the bot returned no usable answer (empty, error prefix, or null),
1.0 otherwise. Separates infrastructure failures from genuine accuracy issues.

Compatible with LangSmith evaluate() signature: (run, example) -> EvaluationResult.
"""

from __future__ import annotations

from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

_NO_ANSWER_PREFIX = "NO ANSWER RETURNED"


def response_quality(run: Run, example: Example) -> EvaluationResult:
    """Deterministic evaluator — no LLM required.

    Score meaning:
        0.0 — response is empty, null, or prefixed with NO_ANSWER_PREFIX
        1.0 — response contains actual content from the bot
    """
    answer = (run.outputs or {}).get("answer", "") if isinstance(run.outputs, dict) else str(run.outputs or "")
    is_empty_or_error = (
        not answer
        or not answer.strip()
        or answer.startswith(_NO_ANSWER_PREFIX)
    )
    return EvaluationResult(
        key="response_quality",
        score=0.0 if is_empty_or_error else 1.0,
        comment=(
            f"Bot returned no usable answer: {answer[:120]}"
            if is_empty_or_error
            else "Bot returned a non-empty response"
        ),
    )
