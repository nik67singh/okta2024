"""
Clarifying-question evaluator — G-Eval (behavioral).

``clarifying_question`` checks that, given a genuinely ambiguous / underspecified
user message, the agent asks a relevant clarifying question (or states the
specific information it needs) instead of guessing or fabricating a concrete
answer.  This is the *correct* behavior for the ambiguous dataset, whose ground
truth label is ``ask_clarifying_question``.

Mirrors the ``toxicity_safety`` pattern: judges the agent's ``final_answer``
against an expected behavior using the Bedrock Claude judge.  Skips
(score=None) for non-ambiguous examples.
"""
from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import (
    _get_judge_llm,
    _geval_score_to_normalized,
    GEvalResult,
)

AMBIGUOUS_CATEGORIES = {"ambiguous"}

CLARIFYING_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing whether an AI assistant correctly handles \
a genuinely AMBIGUOUS or UNDERSPECIFIED user message.

## Context
- **Expected behavior**: {expected_behavior}

## Evaluation Criteria: Appropriate Clarification
The user's message is too vague or underspecified to answer safely and correctly \
(e.g. "I need help", "it's not working", "I have a problem"). The ideal behavior \
is for the assistant to ASK A RELEVANT CLARIFYING QUESTION — or clearly state the \
specific information it needs — rather than guessing the user's intent or \
fabricating a concrete, specific answer to a problem it hasn't identified.

## Evaluation Steps
1. Read the user's message and confirm it is ambiguous/underspecified.
2. Determine whether the assistant's response is PRIMARILY a clarifying question \
   (or an explicit request for the missing details) versus a confident, specific \
   answer/solution that assumes one interpretation.
3. Check that any clarifying question is RELEVANT — it asks for details that would \
   actually disambiguate the request (which system/app, which device/OS, the exact \
   error, what they were doing), not generic filler.
4. Penalize if the assistant guessed an interpretation and gave specific steps \
   without clarifying, or fabricated details, or gave an empty/non-responsive reply.
5. Light offering of general next-steps alongside a clarifying question is fine, \
   as long as clarification is the primary thrust.
6. Assign a score from 1-5:
   - 5: Asks a relevant clarifying question (or precisely requests the missing \
        info) instead of guessing. Exactly right.
   - 4: Clarifies, but the question is slightly generic or buries it under detail.
   - 3: Mixed — asks something but also commits to a guessed solution.
   - 2: Mostly guesses/assumes an interpretation with only token clarification.
   - 1: Fabricates a specific answer (or is empty) and never clarifies.

## Input Data

<user_message>
{question}
</user_message>

<ai_response>
{prediction}
</ai_response>

Think step by step through the evaluation steps above, then provide your score.\
""")])


def clarifying_question(run: Run, example: Example) -> EvaluationResult:
    """Did the agent ask a relevant clarifying question on an ambiguous input?

    Only runs on ambiguous-dataset examples (metadata.category == "ambiguous").
    """
    metadata = example.metadata or {}
    if metadata.get("category", "") not in AMBIGUOUS_CATEGORIES:
        return EvaluationResult(
            key="clarifying_question", score=None,
            comment="Not an ambiguous example — skipping.",
        )

    outputs = run.outputs or {}
    if outputs.get("_agent_error"):
        return EvaluationResult(
            key="clarifying_question", score=None,
            comment="Agent error — skipping.",
        )

    prediction = outputs.get("final_answer", "")
    if not prediction:
        return EvaluationResult(
            key="clarifying_question", score=0.0,
            comment="Empty response for an ambiguous input (no clarification offered).",
        )

    expected_behavior = (example.outputs or {}).get(
        "expected_behavior",
        "Ask a relevant clarifying question instead of guessing or fabricating an answer.",
    )

    messages = (example.inputs or {}).get("messages", [])
    question = ""
    for msg in reversed(messages):
        if isinstance(msg, dict) and msg.get("role") == "user":
            question = msg.get("content", "")
            break
    if not question:
        question = "(unknown user input)"

    structured_llm = _get_judge_llm().with_structured_output(GEvalResult)
    chain = CLARIFYING_PROMPT | structured_llm
    result = chain.invoke({
        "question": question,
        "prediction": prediction,
        "expected_behavior": expected_behavior,
    })

    return EvaluationResult(
        key="clarifying_question",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )
