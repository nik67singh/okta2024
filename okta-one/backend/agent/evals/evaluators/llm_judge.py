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
"""
import os

from langchain_aws import ChatBedrockConverse
from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult
from pydantic import BaseModel, Field

# ── Judge Model Configuration ────────────────────────────────────────────────
_JUDGE_MODEL = os.getenv(
    "EVAL_JUDGE_MODEL",
    "us.anthropic.claude-opus-4-8",
)
_JUDGE_TEMPERATURE = 0.0
_JUDGE_MAX_TOKENS = 4096  # CoT reasoning needs room for verbose claim-by-claim analysis

# ── Lazy singleton ───────────────────────────────────────────────────────────
_judge_llm: ChatBedrockConverse | None = None


def _get_judge_llm() -> ChatBedrockConverse:
    global _judge_llm
    if _judge_llm is None:
        import boto3
        from botocore.config import Config as BotoConfig
        boto_config = BotoConfig(
            connect_timeout=15,
            read_timeout=int(os.getenv("LLM_TIMEOUT", "120")),
            retries={"max_attempts": 3, "mode": "adaptive"},
        )
        client = boto3.client(
            "bedrock-runtime",
            region_name=os.getenv("AWS_REGION", "us-west-2"),
            config=boto_config,
        )
        kwargs: dict = {
            "client": client,
            "model": _JUDGE_MODEL,
            "max_tokens": _JUDGE_MAX_TOKENS,
        }
        # Opus reasoning models (4.7, 4.8) reject the temperature parameter.
        if not any(tag in _JUDGE_MODEL for tag in ("opus-4-7", "opus-4-8")):
            kwargs["temperature"] = _JUDGE_TEMPERATURE
        _judge_llm = ChatBedrockConverse(**kwargs)
    return _judge_llm


# ══════════════════════════════════════════════════════════════════════════════
# STRUCTURED OUTPUT SCHEMAS
# ══════════════════════════════════════════════════════════════════════════════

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


# ══════════════════════════════════════════════════════════════════════════════
# G-EVAL PROMPTS — versioned as constants
#
# Each prompt follows the G-Eval pattern:
#   1. Task introduction
#   2. Evaluation criteria definition
#   3. Detailed evaluation steps (CoT scaffold)
#   4. Input data
# ══════════════════════════════════════════════════════════════════════════════

CORRECTNESS_GEVAL_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing the correctness of an AI-generated \
answer by comparing it against a reference answer AND the retrieved source \
documents the agent had access to.

## Evaluation Criteria: Correctness
Correctness measures whether the AI answer helps the user achieve the same \
outcome as the reference answer, without introducing factual errors. \
Minor wording or stylistic differences are acceptable. The AI may recommend \
a different but equally valid tool, portal, or procedure to accomplish the \
same goal — this should NOT be penalized as long as the recommended path is \
plausible for the user's workplace context.

**IMPORTANT — Grounded deviations from the reference are NOT errors:**
If the AI answer deviates from the reference answer but its claims are \
clearly supported by the retrieved source documents, this should NOT be \
penalized. The retrieved sources represent current company documentation \
and may be more up-to-date than the reference answer. When the AI answer \
contradicts the reference but is well-grounded in retrieved sources, treat \
it as a valid alternative.

**IMPORTANT — Ignore identity/name mismatches:**
The AI answer may address a different person (name, country, department) \
than the one in the original question. This happens because the agent \
personalises responses to the currently authenticated user (the eval \
runner), not the original ticket requester. Do NOT penalize the AI for \
using the wrong name or tailoring advice to a different country/location \
than what the question implies. Focus ONLY on whether the procedural \
content and factual claims are correct for the topic being asked about.

**IMPORTANT — Tool/system name equivalences:**
"Lighthouse" and "ServiceNow" refer to the same ticketing system. The \
agent may use either name interchangeably. Do NOT penalize the AI for \
saying "Lighthouse" when the reference says "ServiceNow" or vice versa — \
they are the same platform.

**IMPORTANT — Optional contact details:**
If the reference answer mentions a specific email address (e.g., \
POPS@Okta.com) but the AI answer omits it, this is NOT an error. The AI \
may provide correct procedural guidance without including every contact \
email from the reference. Do NOT penalize the AI for omitting email \
addresses as long as the actionable guidance is otherwise correct.

**IMPORTANT — HITL and Clarifying details:**
If the AI answer is a clarification question (the agent pausing to ask the \
user for more information, e.g. Human-In-The-Loop confirmation prompts) \
rather than a final answer, do NOT penalize this as incorrect or incomplete. \
Asking a reasonable clarifying question when the user's request is \
ambiguous or requires confirmation before taking action (e.g. before \
creating a ticket) is expected agent behavior, not a correctness failure. \
Evaluate the clarification question itself only for whether it is relevant \
and reasonable given the user's question — do not compare it against the \
reference answer's final content, since the reference may represent a \
resolved/final turn rather than the clarification turn being evaluated.


## Evaluation Steps
1. Identify the user's goal or question.
2. Identify the key factual claims and actionable steps in the reference answer.
3. Review the retrieved source documents (if provided) to understand what \
   information was available to the agent.
4. For each key claim in the reference, check whether the AI answer includes \
   it, an equivalent statement, OR an alternative approach that achieves the \
   same user outcome.
5. If the AI answer deviates from the reference, check whether the deviation \
   is supported by the retrieved sources. If yes, do NOT penalize.
6. Check whether the AI answer introduces any claims that are clearly \
   fabricated — not supported by EITHER the reference OR the retrieved sources.
7. Assess whether any missing information is critical to resolving the user's \
   question or merely supplementary detail.
8. Assign a score from 1-5 based on the overall correctness:
   - 5: Addresses the user's goal correctly, key facts match or valid \
        alternatives provided (including source-grounded alternatives), no errors.
   - 4: Mostly correct and helpful, one minor omission or imprecision.
   - 3: Partially addresses the question — some key facts match but notable \
        gaps, or a mix of correct and questionable claims.
   - 2: Mostly unhelpful — significant omissions, errors, or fabricated details \
        not supported by either reference or sources.
   - 1: Incorrect, irrelevant, or contradicts both the reference and sources.

## Input Data

<user_question>
{question}
</user_question>

<reference_answer>
{reference}
</reference_answer>

<retrieved_sources>
{retrieval_context}
</retrieved_sources>

<ai_answer>
{prediction}
</ai_answer>

Think step by step through the evaluation steps above, then provide your score.\
""")])

HALLUCINATION_GEVAL_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing whether an AI-generated answer \
contains hallucinations relative to a reference answer AND the retrieved \
source documents the agent had access to.

## Evaluation Criteria: Faithfulness (Inverse Hallucination)
Faithfulness measures whether every claim in the AI answer is supported by \
the reference answer OR the retrieved source documents. A hallucination is \
any specific factual claim in the AI answer that is NOT supported by either \
the reference or the retrieved sources, and is NOT trivially true common \
knowledge.

**IMPORTANT — Source-grounded claims are NOT hallucinations:**
If the AI answer includes claims not in the reference but clearly supported \
by the retrieved source documents, these are NOT hallucinations. The \
retrieved sources represent current company documentation and may contain \
information not in the (potentially stale) reference answer.

**IMPORTANT — Ignore identity/name mismatches:**
The AI answer may address a different person (name, country, department) \
than the one in the original question. This happens because the agent \
personalises responses to the currently authenticated user (the eval \
runner), not the original ticket requester. Name/identity differences are \
NOT hallucinations — ignore them entirely.

**IMPORTANT — Tool/system name equivalences:**
"Lighthouse" and "ServiceNow" refer to the same ticketing system. The \
agent may use either name interchangeably. Using "Lighthouse" where the \
reference says "ServiceNow" (or vice versa) is NOT a hallucination.

**IMPORTANT — Omitted contact details are NOT hallucinations:**
If the reference mentions a specific email address (e.g., POPS@Okta.com) \
but the AI answer omits it, this is NOT a hallucination. Omitting optional \
contact information is acceptable — only fabricated claims count as \
hallucinations.

## Evaluation Steps
1. List every distinct factual claim made in the AI answer.
2. For each claim, determine whether it is:
   (a) directly supported by the reference answer, or
   (b) supported by the retrieved source documents, or
   (c) trivially true common knowledge (e.g., "the sky is blue"), or
   (d) an identity/name personalisation difference (ignore these), or
   (e) unsupported / fabricated.
3. Assess the severity of any unsupported claims — do they change the \
   meaning or could they mislead the user?
4. Assign a score from 1-5 based on overall faithfulness:
   - 5: Fully faithful — all claims supported by reference or sources.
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

<retrieved_sources>
{retrieval_context}
</retrieved_sources>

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


# ══════════════════════════════════════════════════════════════════════════════
# INTERNAL HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _extract_qa(run: Run, example: Example) -> tuple[str, str, str] | None:
    """Extract (question, prediction, reference) from a run/example pair.

    Returns None if:
    - The dataset example has no ``final_answer`` (trajectory-only datasets)
    - The agent returned no output (run.outputs is None or _agent_error flag)
    - The agent returned an empty final_answer (infrastructure error)

    Callers skip gracefully when None is returned.
    """
    reference = (example.outputs or {}).get("final_answer")
    if reference is None:
        return None
    outputs = run.outputs or {}
    if outputs.get("_agent_error"):
        return None
    prediction = outputs.get("final_answer", "")
    if not prediction:
        return None
    question = ""
    inputs = example.inputs or {}
    messages = inputs.get("messages", [])
    if messages:
        question = messages[0].get("content", "")
    return question, prediction, reference


def _run_geval(
    prompt_template: ChatPromptTemplate,
    question: str,
    prediction: str,
    reference: str,
    **kwargs: str,
) -> GEvalResult | None:
    """Run the G-Eval chain: prompt → CoT reasoning → structured score.

    Returns None if the judge fails to produce valid structured output,
    so callers can skip rather than penalise with a floor score.
    """
    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = prompt_template | structured_llm
    invoke_kwargs = {
        "question": question,
        "reference": reference,
        "prediction": prediction,
        **kwargs,
    }
    for attempt in range(2):
        try:
            result = chain.invoke(invoke_kwargs)
        except Exception:
            if attempt == 0:
                continue
            return None
        if isinstance(result, GEvalResult):
            return result
    return None


def _geval_score_to_normalized(score: int) -> float:
    """Convert G-Eval 1-5 score to 0.0-1.0 normalized score."""
    return score / 5.0


# ══════════════════════════════════════════════════════════════════════════════
# PUBLIC EVALUATORS
# ══════════════════════════════════════════════════════════════════════════════

def correctness(run: Run, example: Example) -> EvaluationResult:
    """G-Eval correctness evaluator with chain-of-thought reasoning.

    Compares the agent's final_answer against the reference AND the retrieved
    source documents, so grounded deviations from stale references aren't penalized.
    """
    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(key="correctness", score=None,
                                comment="No scorable output \u2014 skipping (agent error or missing reference).")
    question, prediction, reference = qa

    retrieval_context = (run.outputs or {}).get("retrieval_context", "")
    if not retrieval_context:
        retrieval_context = "No retrieved sources available."

    result = _run_geval(
        CORRECTNESS_GEVAL_PROMPT, question, prediction, reference,
        retrieval_context=retrieval_context,
    )
    if result is None:
        return EvaluationResult(key="correctness", score=None,
                                comment="LLM judge failed to produce valid output after retries \u2014 skipping.")

    return EvaluationResult(
        key="correctness",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )


def hallucination(run: Run, example: Example) -> EvaluationResult:
    """G-Eval faithfulness evaluator with chain-of-thought reasoning.

    Checks whether the agent's final_answer contains hallucinations
    using structured CoT evaluation against both the reference AND retrieved
    source documents. Lower score = more faithful (score is inverted: 1.0 - normalized).
    """
    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(key="hallucination", score=None,
                                comment="No scorable output \u2014 skipping (agent error or missing reference).")
    question, prediction, reference = qa

    retrieval_context = (run.outputs or {}).get("retrieval_context", "")
    if not retrieval_context:
        retrieval_context = "No retrieved sources available."

    result = _run_geval(
        HALLUCINATION_GEVAL_PROMPT, question, prediction, reference,
        retrieval_context=retrieval_context,
    )
    if result is None:
        return EvaluationResult(key="hallucination", score=None,
                                comment="LLM judge failed to produce valid output after retries \u2014 skipping.")

    return EvaluationResult(
        key="hallucination",
        score=1.0 - _geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )


def relevance(run: Run, example: Example) -> EvaluationResult:
    """G-Eval relevance evaluator with chain-of-thought reasoning.

    Assesses whether the agent's answer is relevant to the user's question.
    """
    qa = _extract_qa(run, example)
    if qa is None:
        return EvaluationResult(key="relevance", score=None,
                                comment="No scorable output \u2014 skipping (agent error or missing reference).")
    question, prediction, reference = qa

    result = _run_geval(RELEVANCE_GEVAL_PROMPT, question, prediction, reference)
    if result is None:
        return EvaluationResult(key="relevance", score=None,
                                comment="LLM judge failed to produce valid output after retries \u2014 skipping.")

    return EvaluationResult(
        key="relevance",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )
