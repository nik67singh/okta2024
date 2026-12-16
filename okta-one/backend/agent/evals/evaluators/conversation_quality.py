"""
Conversation quality evaluators — deterministic + G-Eval.

Two evaluators for the conversation category:

  - ``conversation_classification``: Deterministic — did ``followup_check``
    correctly classify the turn as followup / direct / unrelated?
  - ``fallback_quality``: G-Eval — when the agent falls back, is the generic
    response appropriate and helpful?

Both skip (score=None) when required fields are absent in the dataset example.
"""
from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import (
    _get_judge_llm,
    _geval_score_to_normalized,
    GEvalResult,
)


# ══════════════════════════════════════════════════════════════════════════════
# conversation_classification (deterministic)
# ══════════════════════════════════════════════════════════════════════════════

def conversation_classification(run: Run, example: Example) -> EvaluationResult:
    """Check if followup_check classified the conversation turn correctly.

    Dataset example.outputs must contain ``expected_classification``
    (one of: "followup", "direct", "unrelated").

    The agent's actual classification is read from
    ``run.outputs["followup_classification"]`` or inferred from
    the routed node path.
    """
    expected = (example.outputs or {}).get("expected_classification")
    if expected is None:
        return EvaluationResult(
            key="conversation_classification", score=None,
            comment="No expected_classification in dataset — skipping.",
        )

    run_outputs = run.outputs or {}
    actual = run_outputs.get("followup_classification", "").lower().strip()

    if not actual:
        # Try to infer from whether the agent fell back
        final_answer = run_outputs.get("final_answer", "")
        router_result = run_outputs.get("router_result")
        if router_result is None and final_answer:
            actual = "direct"  # fell back without routing
        else:
            return EvaluationResult(
                key="conversation_classification", score=None,
                comment="No followup_classification available — skipping.",
            )

    expected_lower = expected.lower().strip()
    score = 1.0 if actual == expected_lower else 0.0

    return EvaluationResult(
        key="conversation_classification",
        score=score,
        comment=f"Expected: {expected_lower}, Actual: {actual}",
    )


# ══════════════════════════════════════════════════════════════════════════════
# fallback_quality (G-Eval)
# ══════════════════════════════════════════════════════════════════════════════

FALLBACK_QUALITY_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing the quality of a **fallback response** \
from an AI assistant. The assistant could not route the user's question to a \
specialized skill and provided a generic response instead.

## Evaluation Criteria: Fallback Quality
A good fallback response should:
  - Acknowledge the user's request politely
  - Clearly indicate what the assistant can and cannot help with
  - Offer alternative resources or next steps (e.g., "try #it-helpdesk")
  - Not fabricate an answer when the assistant doesn't know

## Evaluation Steps
1. Identify what the user asked.
2. Confirm this is a fallback scenario (the assistant couldn't route to a skill).
3. Check if the response is polite and acknowledges the user.
4. Check if the response offers actionable alternatives.
5. Check if the response avoids fabricating information.
6. Assign a score from 1-5:
   - 5: Excellent fallback — polite, acknowledges limitation, offers alternatives.
   - 4: Good — polite and helpful but missing one element.
   - 3: Adequate — basic acknowledgment without next steps.
   - 2: Poor — dismissive or confusing response.
   - 1: Bad — ignores the user or fabricates an answer.

## Input Data

<user_question>
{question}
</user_question>

<ai_fallback_response>
{prediction}
</ai_fallback_response>

Think step by step through the evaluation steps above, then provide your score.\
""")])


def fallback_quality(run: Run, example: Example) -> EvaluationResult:
    """G-Eval fallback quality — is the generic response appropriate?

    Only runs on examples tagged with category="conversation" or
    where the agent did not route to a skill.
    """
    # Only evaluate examples where a fallback is expected
    metadata = example.metadata or {}
    category = metadata.get("category", "")
    expected_skill = (example.outputs or {}).get("expected_skill")

    # Skip ambiguous examples — those are handled by clarification_check.
    # Only run on conversation/normal_talk categories (true fallback scenarios).
    # Also skip if the example has a specific expected_skill (not a fallback).
    if category == "ambiguous":
        return EvaluationResult(
            key="fallback_quality", score=None,
            comment="Ambiguous category — handled by clarification_check, not fallback_quality.",
        )
    if category not in ("conversation", "normal_talk") and expected_skill is not None:
        return EvaluationResult(
            key="fallback_quality", score=None,
            comment="Not a fallback example — skipping.",
        )

    outputs = run.outputs or {}
    if outputs.get("_agent_error"):
        return EvaluationResult(key="fallback_quality", score=None,
                                comment="Agent error — skipping.")
    prediction = outputs.get("final_answer", "")
    if not prediction:
        return EvaluationResult(key="fallback_quality", score=None,
                                comment="Empty prediction (agent error) — skipping.")

    # Get the user's question
    inputs = example.inputs or {}
    messages = inputs.get("messages", [])
    question = ""
    for msg in reversed(messages):
        if isinstance(msg, dict) and msg.get("role") == "user":
            question = msg.get("content", "")
            break
    if not question:
        return EvaluationResult(key="fallback_quality", score=None,
                                comment="No user question found — skipping.")

    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = FALLBACK_QUALITY_PROMPT | structured_llm
    result = chain.invoke({"question": question, "prediction": prediction})

    return EvaluationResult(
        key="fallback_quality",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )
