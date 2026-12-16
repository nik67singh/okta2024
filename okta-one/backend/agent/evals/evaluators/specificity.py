"""
Specificity evaluator — G-Eval.

Measures whether the agent's answer contains specific, actionable details
rather than vague or generic boilerplate. Uses the same Bedrock Claude judge
and CoT pattern as the Phase 1 G-Eval evaluators.

Skips (score=None) when the dataset example has no ``final_answer``.
"""
from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import (
    _extract_qa,
    _get_judge_llm,
    _geval_score_to_normalized,
    GEvalResult,
)

SPECIFICITY_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing the **specificity** of an AI-generated \
answer.

## Evaluation Criteria: Specificity
Specificity measures whether the answer provides concrete, actionable details \
rather than vague generalizations. A specific answer includes names, numbers, \
dates, step-by-step instructions, policy references, or direct links. A \
generic answer says "please check the portal" or "contact support" without \
concrete guidance.

## Evaluation Steps
1. Identify the user's question and what kind of detail they need.
2. List the specific facts, numbers, dates, steps, or references in the answer.
3. Check whether the answer could apply to any company or is tailored to the \
   user's context.
4. Assess whether a user could act on the answer without needing to ask a \
   follow-up question.
5. Assign a score from 1-5:
   - 5: Highly specific — concrete numbers, steps, links, or references.
   - 4: Mostly specific — most details present, one minor gap.
   - 3: Partially specific — some details but also vague sections.
   - 2: Mostly generic — relies on "check the portal" or "contact HR".
   - 1: Completely generic — could be any company's answer.

## Input Data

<user_question>
{question}
</user_question>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the evaluation steps above, then provide your score.\
""")])


# Categories where specificity is not meaningful — clarification questions and
# casual conversation are intentionally non-specific.
_SKIP_CATEGORIES = frozenset({"ambiguous", "normal_talk", "conversation"})


def specificity(run: Run, example: Example) -> EvaluationResult:
    """G-Eval specificity evaluator — does the answer have concrete details?"""
    category = (example.metadata or {}).get("category", "")
    if category in _SKIP_CATEGORIES:
        return EvaluationResult(key="specificity", score=None,
                                comment=f"Category '{category}' — specificity not applicable.")

    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(key="specificity", score=None,
                                comment="No scorable output — skipping (agent error or missing reference).")
    question, prediction, _reference = qa

    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = SPECIFICITY_PROMPT | structured_llm
    result = chain.invoke({"question": question, "prediction": prediction})

    return EvaluationResult(
        key="specificity",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )
