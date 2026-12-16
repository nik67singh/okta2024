"""
Deterministic evaluators for agent output validation.

Contains:
  - exact_match : checks if the agent output exactly matches the reference
  - format_compliance : checks structural compliance (non-empty answer, valid types)

Each evaluator is a callable compatible with the LangSmith ``evaluate()``
function signature: ``(run, example) -> EvaluationResult``.
"""
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult


def exact_match(run: Run, example: Example) -> EvaluationResult:
    """Check if the agent's final_answer exactly matches the reference output.

    Comparison is case-insensitive and whitespace-normalized.
    Skips (score=None) if the dataset example has no final_answer.
    """
    reference = (example.outputs or {}).get("final_answer")
    if reference is None:
        return EvaluationResult(
            key="exact_match", score=None,
            comment="No final_answer in dataset — skipping.",
        )

    prediction = (run.outputs or {}).get("final_answer", "")

    pred_normalized = " ".join(prediction.strip().lower().split())
    ref_normalized = " ".join(reference.strip().lower().split())

    score = 1.0 if pred_normalized == ref_normalized else 0.0

    return EvaluationResult(
        key="exact_match",
        score=score,
        comment=None if score == 1.0 else "Output does not exactly match reference.",
    )


def format_compliance(run: Run, example: Example) -> EvaluationResult:
    """Check structural compliance of the agent output.

    Validates:
      1. final_answer is present and non-empty
      2. final_answer is a string
      3. sources (if present) is a list

    Skips (score=None) when the agent returned an infrastructure error.
    """
    outputs = run.outputs or {}

    if outputs.get("_agent_error"):
        return EvaluationResult(
            key="format_compliance", score=None,
            comment="Agent error — skipping.",
        )

    issues = []

    final_answer = outputs.get("final_answer")
    if not final_answer:
        issues.append("final_answer is missing or empty")
    elif not isinstance(final_answer, str):
        issues.append(f"final_answer is {type(final_answer).__name__}, expected str")

    sources = outputs.get("sources")
    if sources is not None and not isinstance(sources, list):
        issues.append(f"sources is {type(sources).__name__}, expected list")

    score = 1.0 if not issues else 0.0
    comment = "; ".join(issues) if issues else None

    return EvaluationResult(
        key="format_compliance",
        score=score,
        comment=comment,
    )
