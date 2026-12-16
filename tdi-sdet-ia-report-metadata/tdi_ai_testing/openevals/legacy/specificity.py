"""Specificity evaluator — G-Eval.

Measures whether the agent's answer provides concrete, actionable details
(names, numbers, dates, steps, policy references, links) rather than
vague generalisations ("check the portal", "contact support").

Skips (score=None) when the dataset category is ambiguous or smalltalk.
"""

from __future__ import annotations

from langchain_core.prompts import ChatPromptTemplate
from langsmith.evaluation import EvaluationResult
from langsmith.schemas import Example, Run

from tdi_ai_testing.openevals.geval import (
    GEvalResult,
    _extract_qa,
    _get_judge_llm,
    _geval_score_to_normalized,
)

_SKIP_CATEGORIES = frozenset({"ambiguous", "normal_talk", "conversation"})

SPECIFICITY_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing the **specificity** of an AI answer.

## Evaluation Criteria: Specificity
Specificity measures whether the answer provides concrete, actionable \
details rather than vague generalisations. A highly specific answer \
includes exact names, numbers, dates, step-by-step instructions, policy \
references, or links. A generic answer says things like "check the \
portal", "contact support", or "it depends".

## Evaluation Steps
1. Identify the concrete details in the AI answer (proper nouns, \
   numbers, dates, URLs, exact steps).
2. Identify vague or generic phrases that could apply to any question.
3. Assess the ratio of concrete details to generic filler.
4. Consider whether the question warrants a specific answer — some \
   questions legitimately require a general response.
5. Assign a score from 1-5:
   - 5: Highly specific — packed with actionable details.
   - 4: Mostly specific — a few minor gaps.
   - 3: Mixed — some concrete details but also vague sections.
   - 2: Mostly generic — few actionable details.
   - 1: Completely generic — no useful specifics.

## Input Data

<user_question>
{question}
</user_question>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the evaluation steps above, then provide your score.\
""")])


def specificity(run: Run, example: Example) -> EvaluationResult:
    """G-Eval specificity evaluator."""
    category = (example.metadata or {}).get("category", "")
    if category and category.lower() in _SKIP_CATEGORIES:
        return EvaluationResult(
            key="specificity", score=None,
            comment=f"Category '{category}' — skipping specificity.",
        )

    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(
            key="specificity", score=None,
            comment="No reference answer in dataset — skipping.",
        )
    question, prediction, _reference = qa

    if not prediction:
        return EvaluationResult(
            key="specificity", score=0.0,
            comment="Empty prediction.",
        )

    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = SPECIFICITY_PROMPT | structured_llm
    result = chain.invoke({"question": question, "prediction": prediction})

    return EvaluationResult(
        key="specificity",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )
