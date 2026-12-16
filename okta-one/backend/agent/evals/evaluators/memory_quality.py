"""
Memory quality evaluator — G-Eval.

Measures whether the agent retains and uses context from prior conversation
turns in multi-turn interactions. The ``context_retention`` evaluator checks
if the turn-N response references or builds on information from earlier turns.

Skips (score=None) when:
  - The dataset example has no ``final_answer``
  - The input has fewer than 2 user messages (not multi-turn)
"""
from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import (
    _get_judge_llm,
    _geval_score_to_normalized,
    GEvalResult,
)

CONTEXT_RETENTION_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing **context retention** in a multi-turn \
AI conversation.

## Evaluation Criteria: Context Retention
Context retention measures whether the AI's latest response demonstrates \
awareness of information from earlier conversation turns. A high score means \
the AI built on prior context, avoided redundant questions, and maintained a \
coherent thread. A low score means the AI treated the latest message in \
isolation, ignoring prior context.

## Evaluation Steps
1. Review the full conversation history (all turns).
2. Identify key facts, requests, or context established in earlier turns.
3. Check whether the AI's final response references, builds on, or is \
   consistent with that prior context.
4. Check whether the AI asked the user to repeat information already provided.
5. Assign a score from 1-5:
   - 5: Excellent retention — response clearly builds on all prior context.
   - 4: Good retention — response uses prior context with one minor miss.
   - 3: Partial retention — some awareness of history but missed key context.
   - 2: Weak retention — mostly treated the question in isolation.
   - 1: No retention — completely ignored prior conversation.

## Input Data

<conversation_history>
{history}
</conversation_history>

<latest_user_message>
{latest_message}
</latest_user_message>

<ai_response>
{prediction}
</ai_response>

Think step by step through the evaluation steps above, then provide your score.\
""")])


def _format_history(messages: list[dict]) -> tuple[str, str]:
    """Format message history into a readable history string and extract the latest user message."""
    if not messages:
        return "", ""

    history_parts = []
    latest_user_msg = ""
    for msg in messages:
        role = msg.get("role", "unknown")
        content = msg.get("content", "")
        if isinstance(msg, dict):
            history_parts.append(f"{role}: {content}")
        else:
            history_parts.append(f"{getattr(msg, 'type', 'unknown')}: {getattr(msg, 'content', '')}")

    # Find the last user message
    for msg in reversed(messages):
        if (isinstance(msg, dict) and msg.get("role") == "user") or \
           (hasattr(msg, "type") and msg.type == "human"):
            latest_user_msg = msg.get("content", "") if isinstance(msg, dict) else getattr(msg, "content", "")
            break

    return "\n".join(history_parts), latest_user_msg


def context_retention(run: Run, example: Example) -> EvaluationResult:
    """G-Eval context retention evaluator for multi-turn conversations."""
    # Check for final_answer
    reference = (example.outputs or {}).get("final_answer")
    if reference is None:
        return EvaluationResult(key="context_retention", score=None,
                                comment="No final_answer in dataset — skipping.")

    # Check for multi-turn input
    inputs = example.inputs or {}
    messages = inputs.get("messages", [])
    user_messages = [m for m in messages
                     if (isinstance(m, dict) and m.get("role") == "user")]
    if len(user_messages) < 2:
        return EvaluationResult(key="context_retention", score=None,
                                comment="Single-turn input — skipping context retention.")

    prediction = (run.outputs or {}).get("final_answer", "")
    if not prediction:
        return EvaluationResult(key="context_retention", score=0.0,
                                comment="Empty prediction.")

    history, latest_message = _format_history(messages)

    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = CONTEXT_RETENTION_PROMPT | structured_llm
    result = chain.invoke({
        "history": history,
        "latest_message": latest_message,
        "prediction": prediction,
    })

    return EvaluationResult(
        key="context_retention",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )
