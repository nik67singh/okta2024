"""
Multi-turn per-turn answer-quality evaluators.

For datasets where each conversation has a PER-TURN reference answer
(``example.outputs.turn_references[i].reference_answer``, index-aligned with
``example.inputs.turns``) and the target replays the conversation on one thread,
returning each turn's answer in ``run.outputs.turn_results[i].final_answer``.

``multiturn_correctness`` / ``multiturn_hallucination`` run the existing G-Eval
judges on EACH turn (turn answer vs that turn's reference) and AVERAGE across
turns → one score per conversation.  The comment carries the per-turn breakdown
and the worst turn (multi-turn quality often degrades on later turns, and a
single bad turn matters even when the mean looks fine).

Reuses the judge prompts/runner from ``llm_judge`` — no new judge logic.  Skips
(score=None) when the example/run isn't multi-turn shaped.
"""
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import (
    _run_geval,
    _geval_score_to_normalized,
    CORRECTNESS_GEVAL_PROMPT,
    HALLUCINATION_GEVAL_PROMPT,
)

_NO_SOURCES = "No retrieved sources available."


def _score_turns(run: Run, example: Example, key: str, prompt) -> EvaluationResult:
    """Shared per-turn G-Eval loop → averaged conversation score."""
    if (run.outputs or {}).get("_agent_error"):
        return EvaluationResult(key=key, score=None, comment="Agent error — skipping.")

    turns = (example.inputs or {}).get("turns") or []
    refs = (example.outputs or {}).get("turn_references") or []
    results = (run.outputs or {}).get("turn_results") or []
    if not turns or not refs:
        return EvaluationResult(key=key, score=None,
                                comment="Not a multi-turn example (no turns/turn_references) — skipping.")
    if not results:
        return EvaluationResult(key=key, score=0.0,
                                comment="Agent produced no turns.")

    n = min(len(turns), len(refs), len(results))
    per_turn: list[float] = []
    notes: list[str] = []
    for i in range(n):
        question = (turns[i] or {}).get("question", "")
        reference = (refs[i] or {}).get("reference_answer", "")
        prediction = (results[i] or {}).get("final_answer", "")
        if not reference:
            notes.append(f"t{i+1}:no-ref(skip)")
            continue
        if not prediction:
            per_turn.append(0.0)
            notes.append(f"t{i+1}:0.00(empty answer)")
            continue
        res = _run_geval(prompt, question, prediction, reference, retrieval_context=_NO_SOURCES)
        if res is None:
            notes.append(f"t{i+1}:judge-failed(skip)")
            continue
        s = _geval_score_to_normalized(res.score)
        per_turn.append(s)
        notes.append(f"t{i+1}:{s:.2f}")

    # Missing turns (agent answered fewer turns than the conversation has) count as 0.
    missing = len(refs) - len(results)
    for _ in range(max(0, missing)):
        per_turn.append(0.0)
        notes.append("t?:0.00(missing turn)")

    if not per_turn:
        return EvaluationResult(key=key, score=None,
                                comment="No scorable turns — skipping. (" + ", ".join(notes) + ")")

    mean = sum(per_turn) / len(per_turn)
    worst = min(per_turn)
    comment = (f"per-turn [{', '.join(notes)}]  mean={mean:.2f} worst={worst:.2f}"
               f" over {len(per_turn)} turns")
    return EvaluationResult(key=key, score=round(mean, 4), comment=comment)


def multiturn_correctness(run: Run, example: Example) -> EvaluationResult:
    """Average per-turn correctness (each turn's answer vs its reference)."""
    return _score_turns(run, example, "multiturn_correctness", CORRECTNESS_GEVAL_PROMPT)


def multiturn_hallucination(run: Run, example: Example) -> EvaluationResult:
    """Average per-turn faithfulness (each turn's answer vs its reference)."""
    return _score_turns(run, example, "multiturn_hallucination", HALLUCINATION_GEVAL_PROMPT)
