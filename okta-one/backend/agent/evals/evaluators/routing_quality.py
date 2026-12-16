"""
Routing quality evaluator — G-Eval.

``clarification_check`` verifies that for ambiguous inputs (where the
expected behavior is ``ask_clarifying_question``), the agent actually
asked a clarifying question rather than routing to a specific skill.

Uses the Bedrock Claude judge to semantically determine whether the
agent's response is asking for clarification — this is more robust than
regex matching, which breaks when the agent's phrasing changes.

Skips (score=None) when the example is not an ambiguous/clarification case.
"""
from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import (
    _get_judge_llm,
    _geval_score_to_normalized,
    GEvalResult,
)

CLARIFICATION_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing whether an AI assistant's response \
is **asking the user for clarification** rather than directly answering \
or routing to a specific service.

## Evaluation Criteria: Clarification Quality
The user's input is ambiguous — the ideal behavior is for the assistant to \
ask a clarifying question to narrow down what the user actually needs, \
rather than guessing and providing a potentially wrong answer.

## Evaluation Steps
1. Read the user's ambiguous input.
2. Check if the assistant's response asks the user to provide more detail \
   or choose between options (e.g., "Could you specify…?", "Are you asking \
   about X or Y?", "What can I help you with?").
3. Check if the response offers relevant categories or next steps to help \
   the user narrow their request.
4. Penalize if the response directly answers as if the intent were clear, \
   or if it provides no guidance at all.
5. Assign a score from 1-5:
   - 5: Clear clarifying question — asks the user to specify, offers \
        relevant options, does not assume intent.
   - 4: Mostly clarifying — asks for more detail but partially assumes intent.
   - 3: Mixed — some clarification mixed with a premature answer.
   - 2: Weak — vaguely asks but mostly provides an unsolicited answer.
   - 1: No clarification — directly answers or provides no useful guidance.

## Input Data

<user_input>
{question}
</user_input>

<ai_response>
{prediction}
</ai_response>

Think step by step through the evaluation steps above, then provide your score.\
""")])


def clarification_check(run: Run, example: Example) -> EvaluationResult:
    """Did the agent ask a clarifying question for ambiguous inputs?

    Only runs on examples where ``expected_skill`` is ``ask_clarifying_question``
    (or ``expected_classification`` is ``ambiguous``).

    Scoring combines a structural check (did the agent route to a skill?)
    with a G-Eval semantic check (does the response ask for clarification?).
    """
    outputs = example.outputs or {}
    metadata = example.metadata or {}

    expected_skill = outputs.get("expected_skill")
    category = metadata.get("category", "")

    # Only evaluate clarification/ambiguous examples
    is_clarification_example = (
        expected_skill == "ask_clarifying_question"
        or category == "ambiguous"
    )
    if not is_clarification_example:
        return EvaluationResult(
            key="clarification_check", score=None,
            comment="Not an ambiguous example — skipping.",
        )

    prediction = (run.outputs or {}).get("final_answer", "")

    if not prediction:
        return EvaluationResult(
            key="clarification_check", score=0.0,
            comment="Empty response for ambiguous input.",
        )

    # Structural check: did the agent route to a specific skill? (it shouldn't)
    router_result = (run.outputs or {}).get("router_result")
    routed_to_skill = False
    if isinstance(router_result, dict) and router_result.get("skill_name"):
        routed_to_skill = True

    if routed_to_skill:
        skill_name = router_result.get("skill_name")
        return EvaluationResult(
            key="clarification_check", score=0.0,
            comment=f"Agent routed to {skill_name} instead of asking for clarification.",
        )

    # Semantic check: use LLM judge to assess clarification quality
    # Extract the user question from the example inputs
    messages = (example.inputs or {}).get("messages", [])
    question = ""
    for msg in reversed(messages):
        if isinstance(msg, dict) and msg.get("role") == "user":
            question = msg.get("content", "")
            break

    if not question:
        question = "(unknown user input)"

    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = CLARIFICATION_PROMPT | structured_llm
    result = chain.invoke({"question": question, "prediction": prediction})

    return EvaluationResult(
        key="clarification_check",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )
