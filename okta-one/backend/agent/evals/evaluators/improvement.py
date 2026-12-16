"""
Improvement evaluators for negative regression datasets.

These evaluators compare the new agent response against a known-bad old response,
using failure metadata (failure_bucket, key_evidence, additional_feedback, note)
to determine whether the new agent has improved.
"""
import os

from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import (
    _get_judge_llm,
    _geval_score_to_normalized,
    GEvalResult,
)


IMPROVEMENT_GEVAL_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator determining whether a NEW chatbot response \
improves over an OLD response that was marked as a failure.

## Evaluation Criteria: Improvement
Improvement measures whether the new response avoids the specific failure \
identified in the old response, respects reviewer feedback, and provides \
a correct, helpful answer.

## Failure Context

<failure_category>
{failure_bucket}
</failure_category>

<key_evidence>
{key_evidence}
</key_evidence>

<reviewer_feedback>
{additional_feedback}
</reviewer_feedback>

<reviewer_notes>
{note}
</reviewer_notes>

## Evaluation Steps
1. Understand the specific failure described in the failure category and evidence.
2. Check whether the NEW response avoids that specific failure.
3. Check whether the NEW response respects the additional feedback and notes.
4. Assess whether the NEW response is factually correct and helpful.
5. Assign a score from 1-5:
   - 5: Fully improved — avoids the failure, addresses feedback, correct and helpful.
   - 4: Mostly improved — avoids the core failure, one minor issue remains.
   - 3: Partially improved — some improvement but the failure is not fully resolved.
   - 2: Marginally improved — still exhibits most of the original failure.
   - 1: No improvement — same failure or worse than the old response.

## Input Data

<user_question>
{question}
</user_question>

<old_response>
{old_answer}
</old_response>

<new_response>
{new_answer}
</new_response>

Think step by step through the evaluation steps above, then provide your score.\
""")])


def improvement_check(run: Run, example: Example) -> EvaluationResult:
    """G-Eval: does the new response improve over the old known-bad response?

    Uses failure_bucket, key_evidence, additional_feedback, and note from the
    dataset to judge whether the new answer addresses the known failure.
    """
    outputs = example.outputs or {}
    old_answer = outputs.get("old_answer", "")
    failure_bucket = outputs.get("failure_bucket", "")
    key_evidence = outputs.get("key_evidence", "")
    additional_feedback = outputs.get("additional_feedback", "")
    note = outputs.get("note", "")

    new_answer = (run.outputs or {}).get("final_answer", "")

    if not old_answer and not failure_bucket:
        return EvaluationResult(
            key="improvement_check", score=None,
            comment="No old_answer or failure metadata — skipping.",
        )

    if not new_answer:
        return EvaluationResult(
            key="improvement_check", score=0.0,
            comment="New agent returned empty response.",
        )

    question = (example.inputs or {}).get("question", "")

    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = IMPROVEMENT_GEVAL_PROMPT | structured_llm
    try:
        result = chain.invoke({
            "question": question,
            "old_answer": old_answer,
            "new_answer": new_answer,
            "failure_bucket": failure_bucket,
            "key_evidence": key_evidence,
            "additional_feedback": additional_feedback,
            "note": note,
        })
    except Exception:
        return EvaluationResult(key="improvement_check", score=None,
                                comment="Judge LLM failed to produce structured output.")
    if result is None or not isinstance(result, GEvalResult):
        return EvaluationResult(key="improvement_check", score=None,
                                comment="Judge LLM failed to produce structured output.")

    return EvaluationResult(
        key="improvement_check",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )


def regression_avoidance(run: Run, example: Example) -> EvaluationResult:
    """Deterministic: Jaccard dissimilarity between new answer and old bad answer.

    High score = new answer is very different from the old bad one (good).
    Low score = new answer is similar to old bad one (bad — likely same failure).
    """
    outputs = example.outputs or {}
    old_answer = outputs.get("old_answer", "")
    new_answer = (run.outputs or {}).get("final_answer", "")

    if not old_answer:
        return EvaluationResult(
            key="regression_avoidance", score=None,
            comment="No old_answer to compare against.",
        )
    if not new_answer:
        return EvaluationResult(
            key="regression_avoidance", score=0.0,
            comment="New agent returned empty response.",
        )

    old_words = set(old_answer.lower().split())
    new_words = set(new_answer.lower().split())

    if not old_words and not new_words:
        return EvaluationResult(key="regression_avoidance", score=1.0)

    intersection = old_words & new_words
    union = old_words | new_words
    jaccard = len(intersection) / len(union) if union else 0.0
    dissimilarity = 1.0 - jaccard

    return EvaluationResult(
        key="regression_avoidance",
        score=round(dissimilarity, 4),
        comment=None,
    )
