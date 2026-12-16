"""Context retention evaluator — G-Eval.

Measures whether the agent retains and uses context from prior conversation
turns in multi-turn interactions.

Skips (score=None) when:
  - The dataset example has no reference answer
  - The input has fewer than 2 user messages (not multi-turn)
"""

from __future__ import annotations

from langchain_core.prompts import ChatPromptTemplate
from langsmith.evaluation import EvaluationResult
from langsmith.schemas import Example, Run

from tdi_ai_testing.openevals.geval import (
    GEvalResult,
    _ci_get,
    _get_judge_llm,
    _geval_score_to_normalized,
    _OUTPUT_KEYS,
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
    """Format message list into (history_string, latest_user_message)."""
    if not messages:
        return "", ""

    parts: list[str] = []
    for msg in messages:
        role = msg.get("role", "unknown") if isinstance(msg, dict) else "unknown"
        content = msg.get("content", "") if isinstance(msg, dict) else str(msg)
        parts.append(f"{role}: {content}")

    latest_user_msg = ""
    for msg in reversed(messages):
        if isinstance(msg, dict) and msg.get("role") == "user":
            latest_user_msg = msg.get("content", "")
            break

    return "\n".join(parts), latest_user_msg


def context_retention(run: Run, example: Example) -> EvaluationResult:
    """G-Eval context retention evaluator for multi-turn conversations."""
    reference = _ci_get(example.outputs or {}, _OUTPUT_KEYS)
    if reference is None:
        return EvaluationResult(
            key="context_retention", score=None,
            comment="No reference answer in dataset — skipping.",
        )

    messages = (example.inputs or {}).get("messages", [])
    user_messages = [
        m for m in messages
        if isinstance(m, dict) and m.get("role") == "user"
    ]
    if len(user_messages) < 2:
        return EvaluationResult(
            key="context_retention", score=None,
            comment="Single-turn input — skipping context retention.",
        )

    prediction = _ci_get(run.outputs or {}, _OUTPUT_KEYS) or ""
    if not prediction:
        return EvaluationResult(
            key="context_retention", score=0.0,
            comment="Empty prediction.",
        )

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
