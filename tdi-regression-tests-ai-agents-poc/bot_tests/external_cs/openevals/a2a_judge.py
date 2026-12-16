"""A2A unified judge — scores all 5 quality metrics in a single LLM call.

Implements the dev team's judge prompt from a2a.yaml. The judge receives:
  - user_query: the original user question
  - instructions_content: the full hydrated system prompt (from LangSmith trace)
  - assistant_response: the agent's answer

Returns all 5 scores (0.0-1.0 continuous) + per-metric reasoning in one call.

Usage:
    from a2a_judge import run_a2a_judge

    result = run_a2a_judge(
        user_query="How do I reset MFA?",
        instructions_content="<full system prompt with KB context>",
        assistant_response="To reset MFA, go to...",
    )
    print(result.scores)  # {"helpfulness": 0.75, "accuracy_logic": 0.85, ...}
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field

from langchain_aws import ChatBedrockConverse

from tdi_ai_testing.openevals.geval import _DEFAULT_JUDGE_MODEL

logger = logging.getLogger(__name__)

_A2A_MAX_TOKENS = 2048
_a2a_judge_llm: ChatBedrockConverse | None = None


def _get_a2a_judge_llm() -> ChatBedrockConverse:
    """Lazy singleton for the A2A judge LLM (higher max_tokens than standard G-Eval)."""
    global _a2a_judge_llm
    if _a2a_judge_llm is not None:
        return _a2a_judge_llm

    _a2a_judge_llm = ChatBedrockConverse(
        model=os.getenv("EVAL_JUDGE_MODEL", _DEFAULT_JUDGE_MODEL),
        region_name=os.getenv("AWS_REGION", "us-west-2"),
        temperature=0.0,
        max_tokens=_A2A_MAX_TOKENS,
    )
    return _a2a_judge_llm


_QUALITY_METRICS = [
    "helpfulness",
    "accuracy_logic",
    "actionability_depth",
    "tone_formatting",
    "prompt_adherence",
]


@dataclass
class A2AJudgeResult:
    user_intent: str = ""
    scores: dict[str, float] = field(default_factory=dict)
    reasoning: dict[str, str] = field(default_factory=dict)
    raw_output: str = ""


def run_a2a_judge(
    user_query: str,
    instructions_content: str,
    assistant_response: str,
    judge_prompt_template: str = "",
) -> A2AJudgeResult:
    """Run the unified A2A judge prompt. Returns all 5 scores in one call.

    Args:
        user_query: The user's original question.
        instructions_content: Full hydrated system prompt from LangSmith trace.
        assistant_response: The agent's response text.
        judge_prompt_template: The judge prompt with {{placeholders}}.
            If empty, uses the default from a2a_prompts (must be imported by caller).

    Returns:
        A2AJudgeResult with scores dict, reasoning dict, and raw output.
    """
    if not judge_prompt_template:
        raise ValueError("judge_prompt_template is required")

    prompt = judge_prompt_template.replace("{{user_query}}", user_query)
    prompt = prompt.replace("{{instructions_content}}", instructions_content)
    prompt = prompt.replace("{{assistant_response}}", assistant_response)

    llm = _get_a2a_judge_llm()
    try:
        response = llm.invoke(prompt)
        raw_output = response.content
    except Exception as exc:
        logger.error("A2A judge call failed: %s", exc)
        return A2AJudgeResult(
            scores={m: 0.0 for m in _QUALITY_METRICS},
            reasoning={m: f"Judge call failed: {exc}" for m in _QUALITY_METRICS},
            raw_output=str(exc),
        )

    return _parse_judge_response(raw_output)


def _parse_judge_response(raw_output: str) -> A2AJudgeResult:
    """Parse JSON verdict from judge response."""
    json_match = re.search(r"\{[\s\S]*\}", raw_output)
    if not json_match:
        logger.warning("Could not find JSON in judge response")
        return A2AJudgeResult(
            scores={m: 0.0 for m in _QUALITY_METRICS},
            reasoning={m: "Failed to parse judge JSON output" for m in _QUALITY_METRICS},
            raw_output=raw_output,
        )

    try:
        data = json.loads(json_match.group())
    except json.JSONDecodeError as exc:
        logger.warning("JSON parse error in judge response: %s", exc)
        return A2AJudgeResult(
            scores={m: 0.0 for m in _QUALITY_METRICS},
            reasoning={m: f"JSON parse error: {exc}" for m in _QUALITY_METRICS},
            raw_output=raw_output,
        )

    verdict = data.get("verdict", data)
    scores = verdict.get("scores", {})
    reasoning = verdict.get("reasoning", {})

    validated_scores = {}
    for m in _QUALITY_METRICS:
        val = scores.get(m, 0.0)
        validated_scores[m] = max(0.0, min(1.0, float(val)))

    return A2AJudgeResult(
        user_intent=verdict.get("user_intent", ""),
        scores=validated_scores,
        reasoning={m: reasoning.get(m, "") for m in _QUALITY_METRICS},
        raw_output=raw_output,
    )
