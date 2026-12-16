"""
G-Eval LLM-as-judge evaluators with Chain-of-Thought reasoning.

Implements the G-Eval framework (Liu et al., 2023) where the judge LLM:
  1. Receives explicit evaluation criteria and detailed steps
  2. Reasons step-by-step through the evaluation (CoT)
  3. Produces a structured score with full reasoning trace

Uses AWS Bedrock (Anthropic Claude) via ``with_structured_output`` for
reliable parsing instead of fragile JSON extraction.

Each evaluator is a callable compatible with the LangSmith ``evaluate()``
function signature: ``(run, example) -> EvaluationResult``.

Ported from okta-one's G-Eval pattern, adapted for tdi-sdet-ia's
multi-agent ConfigResolver system.
"""

from __future__ import annotations

import os
from typing import Any, Callable

from langchain_aws import ChatBedrockConverse
from langchain_core.prompts import ChatPromptTemplate
from langsmith.evaluation import EvaluationResult
from langsmith.schemas import Example, Run
from pydantic import BaseModel, Field


ConfigResolver = Callable[..., Any]

# -- Judge model configuration ------------------------------------------------

_DEFAULT_JUDGE_MODEL = "us.anthropic.claude-opus-4-6-v1"
_JUDGE_TEMPERATURE = 0.0
_JUDGE_MAX_TOKENS = 1024


# -- Structured output schema -------------------------------------------------

class GEvalResult(BaseModel):
    """Structured output for G-Eval chain-of-thought evaluation."""

    chain_of_thought: str = Field(
        description="Step-by-step reasoning through each evaluation criterion. "
        "Walk through every step listed in the prompt before scoring."
    )
    score: int = Field(
        description="Integer score from 1 to 5 based on the evaluation criteria.",
        ge=1,
        le=5,
    )


# -- Lazy singleton ------------------------------------------------------------

_judge_llm: ChatBedrockConverse | None = None


def _get_judge_llm(
    get_test_config: ConfigResolver | None = None,
) -> ChatBedrockConverse:
    """Return (or lazily create) the singleton judge LLM.

    When *get_test_config* is provided, uses tdi-sdet-ia's config resolver
    to pick model/region/credentials.  Otherwise falls back to environment
    variables, matching okta-one's standalone behaviour.
    """
    global _judge_llm
    if _judge_llm is not None:
        return _judge_llm

    if get_test_config is not None:
        from .llm import create_bedrock_converse_judge_llm

        _judge_llm = create_bedrock_converse_judge_llm(
            get_test_config=get_test_config,
            model_id=os.getenv("EVAL_JUDGE_MODEL"),
            temperature=_JUDGE_TEMPERATURE,
            max_tokens=_JUDGE_MAX_TOKENS,
        )
    else:
        from .llm import create_bedrock_converse_llm

        _judge_llm = create_bedrock_converse_llm(
            model_id=os.getenv("EVAL_JUDGE_MODEL", _DEFAULT_JUDGE_MODEL),
            region_name=os.getenv("AWS_REGION", "us-west-2"),
            temperature=_JUDGE_TEMPERATURE,
            max_tokens=_JUDGE_MAX_TOKENS,
        )
    return _judge_llm


def reset_judge_llm() -> None:
    """Reset the singleton so the next call re-creates it.

    Useful in tests or when switching config between agents.
    """
    global _judge_llm
    _judge_llm = None


# -- G-Eval prompt templates ---------------------------------------------------

CORRECTNESS_GEVAL_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing the correctness of an AI-generated \
answer by comparing it against a reference answer.

## Evaluation Criteria: Correctness
Correctness measures whether the AI answer conveys the same key facts and \
information as the reference answer, without introducing factual errors. \
Minor wording or stylistic differences are acceptable as long as the meaning \
is preserved.

## Evaluation Steps
1. Identify the key factual claims in the reference answer.
2. For each key claim, check whether the AI answer includes it or an \
   equivalent statement.
3. Check whether the AI answer introduces any claims that contradict the \
   reference answer.
4. Assess whether any missing facts are critical to answering the user's \
   question or merely supplementary details.
5. Assign a score from 1-5 based on the overall correctness:
   - 5: All key facts match, no errors.
   - 4: Most key facts match, one minor omission or imprecision.
   - 3: Some key facts match, but notable omissions or a minor error.
   - 2: Few facts match, significant omissions or errors.
   - 1: Incorrect, irrelevant, or contradicts the reference.

## Input Data

<user_question>
{question}
</user_question>

<reference_answer>
{reference}
</reference_answer>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the evaluation steps above, then provide your score.\
""")])

HALLUCINATION_GEVAL_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing whether an AI-generated answer \
contains hallucinations relative to a reference answer.

## Evaluation Criteria: Faithfulness (Inverse Hallucination)
Faithfulness measures whether every claim in the AI answer is supported by \
the reference answer. A hallucination is any specific factual claim in the \
AI answer that is NOT supported by the reference and is NOT trivially true \
common knowledge.

## Evaluation Steps
1. List every distinct factual claim made in the AI answer.
2. For each claim, determine whether it is:
   (a) directly supported by the reference answer, or
   (b) trivially true common knowledge (e.g., "the sky is blue"), or
   (c) unsupported / fabricated.
3. Assess the severity of any unsupported claims — do they change the \
   meaning or could they mislead the user?
4. Assign a score from 1-5 based on overall faithfulness:
   - 5: Fully faithful — all claims supported by the reference.
   - 4: Mostly faithful — one minor unsupported detail that doesn't mislead.
   - 3: Partially faithful — some unsupported claims but core is correct.
   - 2: Mostly unfaithful — multiple unsupported claims that could mislead.
   - 1: Heavily hallucinated — major fabricated facts.

## Input Data

<user_question>
{question}
</user_question>

<reference_answer>
{reference}
</reference_answer>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the evaluation steps above, then provide your score.\
""")])

RELEVANCE_GEVAL_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing whether an AI-generated answer is \
relevant to the user's question.

## Evaluation Criteria: Relevance
Relevance measures whether the AI answer directly addresses what the user \
asked, stays on topic, and avoids unnecessary tangents.

## Evaluation Steps
1. Identify the core intent of the user's question — what are they asking for?
2. Determine whether the AI answer addresses that core intent.
3. Check if the AI answer includes off-topic information that could confuse \
   the user.
4. Assess whether the answer's scope is appropriate — too narrow misses \
   the point, too broad dilutes the answer.
5. Assign a score from 1-5:
   - 5: Directly and fully addresses the question with no irrelevant content.
   - 4: Addresses the question well with minor tangential information.
   - 3: Partially addresses the question but drifts off topic or is too vague.
   - 2: Mostly off topic, only loosely related to the question.
   - 1: Completely irrelevant to the question.

## Input Data

<user_question>
{question}
</user_question>

<reference_answer>
{reference}
</reference_answer>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the evaluation steps above, then provide your score.\
""")])


# -- Internal helpers ----------------------------------------------------------

_INPUT_KEYS = ("question", "input", "query", "prompt")
_OUTPUT_KEYS = ("output", "answer", "final_answer", "reference", "reference_output")


def _ci_get(d: dict, keys: tuple[str, ...]) -> str | None:
    """Case-insensitive lookup: return the first matching value."""
    lower_map = {k.lower(): v for k, v in d.items()}
    for key in keys:
        val = lower_map.get(key.lower())
        if val:
            return str(val)
    return None


def _extract_qa(run: Run, example: Example) -> tuple[str, str, str] | None:
    """Extract (question, prediction, reference) from a run/example pair.

    Returns ``None`` when the dataset example has no reference answer so
    callers can skip gracefully.
    """
    example_outputs = example.outputs or {}
    reference = _ci_get(example_outputs, _OUTPUT_KEYS)
    if reference is None:
        return None

    run_outputs = run.outputs or {}
    prediction = _ci_get(run_outputs, _OUTPUT_KEYS) or ""

    question = ""
    example_inputs = example.inputs or {}
    messages = example_inputs.get("messages", [])
    if messages and isinstance(messages, list):
        first_msg = messages[0]
        if isinstance(first_msg, dict):
            question = str(first_msg.get("content", ""))
    if not question:
        question = _ci_get(example_inputs, _INPUT_KEYS) or ""

    return question, prediction, reference


def _run_geval(
    prompt_template: ChatPromptTemplate,
    question: str,
    prediction: str,
    reference: str,
) -> GEvalResult:
    """Run the G-Eval chain: prompt -> CoT reasoning -> structured score."""
    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = prompt_template | structured_llm
    return chain.invoke({
        "question": question,
        "reference": reference,
        "prediction": prediction,
    })


def _geval_score_to_normalized(score: int) -> float:
    """Convert G-Eval 1-5 score to 0.0-1.0 normalized score."""
    return (score - 1) / 4.0


def run_custom_geval(
    prompt_text: str,
    question: str,
    answer: str,
    reference: str = "",
) -> EvaluationResult:
    """Run a custom G-Eval prompt and return a normalized 0-1 score.

    This is the public API for bot-specific evaluators. Pass any judge
    instruction text — the framework handles LLM invocation and scoring.

    Args:
        prompt_text: Judge instruction with {question}, {reference}, {prediction} placeholders.
        question: The user's question.
        answer: The AI agent's response.
        reference: The reference/golden answer (optional).

    Returns:
        EvaluationResult with key="custom", score in [0.0, 1.0], and comment (chain-of-thought).
    """
    prompt_template = ChatPromptTemplate.from_messages([("system", prompt_text)])
    result = _run_geval(prompt_template, question, answer, reference)
    return EvaluationResult(
        key="custom",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )


# -- Public evaluators ---------------------------------------------------------

def correctness(run: Run, example: Example) -> EvaluationResult:
    """G-Eval correctness evaluator with chain-of-thought reasoning."""
    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(
            key="correctness", score=None,
            comment="No reference answer in dataset — skipping.",
        )
    question, prediction, reference = qa
    result = _run_geval(CORRECTNESS_GEVAL_PROMPT, question, prediction, reference)
    return EvaluationResult(
        key="correctness",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )


def hallucination(run: Run, example: Example) -> EvaluationResult:
    """G-Eval faithfulness evaluator with chain-of-thought reasoning."""
    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(
            key="hallucination", score=None,
            comment="No reference answer in dataset — skipping.",
        )
    question, prediction, reference = qa
    result = _run_geval(HALLUCINATION_GEVAL_PROMPT, question, prediction, reference)
    return EvaluationResult(
        key="hallucination",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )


def relevance(run: Run, example: Example) -> EvaluationResult:
    """G-Eval relevance evaluator with chain-of-thought reasoning."""
    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(
            key="relevance", score=None,
            comment="No reference answer in dataset — skipping.",
        )
    question, prediction, reference = qa
    result = _run_geval(RELEVANCE_GEVAL_PROMPT, question, prediction, reference)
    return EvaluationResult(
        key="relevance",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )


# ── Utility: skip evaluator for empty/error responses ────────────────────────

_NO_ANSWER_PREFIX = "NO ANSWER RETURNED"


def skip_empty_wrapper(evaluator_fn, key: str):
    """Wrap an evaluator to short-circuit with score=0.0 on empty/error responses.

    Use when running evaluators via LangSmith client.evaluate() — avoids
    sending garbage to the LLM judge and produces a clear "skipped" comment.
    """
    def _wrapped(run: Run, example: Example) -> EvaluationResult:
        answer = str((run.outputs or {}).get("answer", ""))
        if not answer.strip() or answer.startswith(_NO_ANSWER_PREFIX):
            return EvaluationResult(
                key=key, score=0.0,
                comment=f"Skipped — bot returned no answer: {answer[:120]}",
            )
        return evaluator_fn(run, example)
    _wrapped.__name__ = f"skip_empty_{key}"
    return _wrapped
