"""
Composite reward evaluator — 5 sub-scores + 1 weighted composite.

Scores the agent on:
  1. Intent accuracy  (40%) — did the router pick the correct skill?
  2. Keyword coverage (20%) — do expected resolution keywords appear?
  3. LLM judge quality (25%) — is the response correct, actionable, complete?
  4. Structural quality (10%) — numbered steps, appropriate length?
  5. Efficiency (5%) — token usage penalty

Each dimension is exposed as an independent evaluator (for LangSmith
per-metric visibility) plus a single composite.
"""
import re

from langchain_core.prompts import ChatPromptTemplate
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.llm_judge import (
    _get_judge_llm,
    _geval_score_to_normalized,
    GEvalResult,
)

# ── Weights ─────────────────────────────────────────────────────────────────
WEIGHTS = {
    "intent": 0.40,
    "keywords": 0.20,
    "llm_quality": 0.25,
    "structure": 0.10,
    "efficiency": 0.05,
}

# ── Structural constants ────────────────────────────────────────────────────
_MIN_WORDS = 30
_MAX_WORDS = 400
_STEP_PATTERN = re.compile(r"(?:^\s*\d+[.)]\s)|(?:^\s*[-•]\s)", re.MULTILINE)

# ── Efficiency constants ────────────────────────────────────────────────────
_TOKEN_BUDGET = 2000
_CHARS_PER_TOKEN_ESTIMATE = 4

# ── LLM quality prompt ──────────────────────────────────────────────────────
REWARD_QUALITY_PROMPT = ChatPromptTemplate.from_messages([("system", """\
You are an expert evaluator assessing the overall quality of an AI assistant's \
response to a workplace support question.

## Evaluation Criteria: Response Quality
Assess whether the response is correct, actionable, complete, and professional.

## Evaluation Steps
1. Is the response factually accurate given the question context?
2. Does it provide clear, actionable next steps the user can follow?
3. Is it complete — does it address the full scope of the question?
4. Is the tone professional and appropriate for a workplace assistant?
5. Does it avoid unnecessary filler or repetition?
6. Assign a score from 1-5:
   - 5: Excellent — accurate, actionable, complete, professional.
   - 4: Good — mostly correct and helpful, minor gaps.
   - 3: Acceptable — partially addresses the question, some gaps.
   - 2: Poor — mostly unhelpful, major gaps or inaccuracies.
   - 1: Failure — irrelevant, incorrect, or unprofessional.

## Input Data

<user_question>
{question}
</user_question>

<ai_response>
{prediction}
</ai_response>

Think step by step through the evaluation steps above, then provide your score.\
""")])


# ══════════════════════════════════════════════════════════════════════════════
# INDIVIDUAL EVALUATORS
# ══════════════════════════════════════════════════════════════════════════════

def reward_intent_accuracy(run: Run, example: Example) -> EvaluationResult:
    """Binary match: actual skill == expected skill."""
    expected = (example.metadata or {}).get("expected_skill", "")
    if not expected:
        return EvaluationResult(
            key="reward_intent_accuracy", score=None,
            comment="No expected_skill in metadata — skipping.",
        )

    router_result = (run.outputs or {}).get("router_result")
    actual = ""
    if isinstance(router_result, dict):
        actual = router_result.get("skill_name", "") or ""

    score = 1.0 if actual.lower() == expected.lower() else 0.0
    return EvaluationResult(
        key="reward_intent_accuracy", score=score,
        comment=f"expected={expected}, actual={actual}",
    )


def reward_keyword_coverage(run: Run, example: Example) -> EvaluationResult:
    """Fraction of gold keywords found in the response (case-insensitive)."""
    gold_keywords = (example.outputs or {}).get("gold_keywords", [])
    if not gold_keywords:
        return EvaluationResult(
            key="reward_keyword_coverage", score=None,
            comment="No gold_keywords in example — skipping.",
        )

    response = (run.outputs or {}).get("final_answer", "").lower()
    hits = sum(1 for kw in gold_keywords if kw.lower() in response)
    score = hits / len(gold_keywords)

    return EvaluationResult(
        key="reward_keyword_coverage", score=score,
        comment=f"{hits}/{len(gold_keywords)} keywords found.",
    )


def reward_llm_quality(run: Run, example: Example) -> EvaluationResult:
    """G-Eval quality score for the response."""
    prediction = (run.outputs or {}).get("final_answer", "")
    if not prediction:
        return EvaluationResult(
            key="reward_llm_quality", score=0.0,
            comment="Empty response.",
        )

    messages = (example.inputs or {}).get("messages", [])
    question = ""
    for msg in reversed(messages):
        if isinstance(msg, dict) and msg.get("role") == "user":
            question = msg.get("content", "")
            break

    if not question:
        return EvaluationResult(
            key="reward_llm_quality", score=None,
            comment="No user question found — skipping.",
        )

    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(GEvalResult)
    chain = REWARD_QUALITY_PROMPT | structured_llm
    try:
        result = chain.invoke({"question": question, "prediction": prediction})
    except Exception:
        return EvaluationResult(
            key="reward_llm_quality", score=0.0,
            comment="LLM judge returned invalid structured output.",
        )
    if not isinstance(result, GEvalResult):
        return EvaluationResult(
            key="reward_llm_quality", score=0.0,
            comment="LLM judge returned invalid structured output.",
        )

    return EvaluationResult(
        key="reward_llm_quality",
        score=_geval_score_to_normalized(result.score),
        comment=result.chain_of_thought,
    )


def reward_structure(run: Run, example: Example) -> EvaluationResult:
    """Deterministic structural quality check: steps + word count."""
    prediction = (run.outputs or {}).get("final_answer", "")
    if not prediction:
        return EvaluationResult(
            key="reward_structure", score=0.0,
            comment="Empty response.",
        )

    words = prediction.split()
    word_count = len(words)

    # Length score: 1.0 if within bounds, linearly penalized otherwise
    if _MIN_WORDS <= word_count <= _MAX_WORDS:
        length_score = 1.0
    elif word_count < _MIN_WORDS:
        length_score = word_count / _MIN_WORDS
    else:
        length_score = max(0.0, 1.0 - (word_count - _MAX_WORDS) / _MAX_WORDS)

    # Steps score: presence of numbered/bulleted structure
    steps_found = len(_STEP_PATTERN.findall(prediction))
    steps_score = min(1.0, steps_found / 3.0) if steps_found > 0 else 0.0

    score = 0.6 * length_score + 0.4 * steps_score

    return EvaluationResult(
        key="reward_structure", score=score,
        comment=f"words={word_count}, steps={steps_found}, length_score={length_score:.2f}, steps_score={steps_score:.2f}",
    )


def reward_efficiency(run: Run, example: Example) -> EvaluationResult:
    """Token efficiency — penalizes excessive token usage."""
    prediction = (run.outputs or {}).get("final_answer", "")
    if not prediction:
        return EvaluationResult(
            key="reward_efficiency", score=0.0,
            comment="Empty response.",
        )

    # Estimate tokens from response length if run.total_tokens unavailable
    total_tokens = getattr(run, "total_tokens", None)
    if not total_tokens:
        total_tokens = len(prediction) // _CHARS_PER_TOKEN_ESTIMATE

    if total_tokens <= _TOKEN_BUDGET:
        score = 1.0
    else:
        overage_ratio = (total_tokens - _TOKEN_BUDGET) / _TOKEN_BUDGET
        score = max(0.0, 1.0 - overage_ratio)

    return EvaluationResult(
        key="reward_efficiency", score=score,
        comment=f"tokens≈{total_tokens}, budget={_TOKEN_BUDGET}",
    )


# ══════════════════════════════════════════════════════════════════════════════
# COMPOSITE EVALUATOR
# ══════════════════════════════════════════════════════════════════════════════

def reward_composite(run: Run, example: Example) -> EvaluationResult:
    """Weighted composite reward across all 5 dimensions.

    Adjusts weights if a component returns score=None (skipped).
    """
    components = {
        "intent": reward_intent_accuracy(run, example),
        "keywords": reward_keyword_coverage(run, example),
        "llm_quality": reward_llm_quality(run, example),
        "structure": reward_structure(run, example),
        "efficiency": reward_efficiency(run, example),
    }

    weighted_sum = 0.0
    total_weight = 0.0

    for key, result in components.items():
        if result.score is not None:
            weighted_sum += WEIGHTS[key] * result.score
            total_weight += WEIGHTS[key]

    if total_weight == 0.0:
        return EvaluationResult(
            key="reward_composite", score=None,
            comment="All components skipped.",
        )

    score = weighted_sum / total_weight

    parts = []
    for key, result in components.items():
        if result.score is not None:
            parts.append(f"{key}={result.score:.2f}")
        else:
            parts.append(f"{key}=skip")

    return EvaluationResult(
        key="reward_composite", score=score,
        comment=f"Weighted composite: {', '.join(parts)}",
    )
