"""Shared evaluator builder helpers for OpenEvals test suites."""

from __future__ import annotations

from typing import Any, Callable

from openevals import create_llm_as_judge

from tdi_ai_testing.openevals.llm import create_bedrock_judge_llm


ConfigResolver = Callable[..., Any]


def create_bedrock_llm_judge(
    *,
    get_test_config: ConfigResolver,
    prompt: str,
    feedback_key: str,
    model_id: str | None = None,
    temperature: float = 0,
    **kwargs: Any,
):
    """Create an OpenEvals LLM-as-judge evaluator backed by Bedrock."""
    judge = create_bedrock_judge_llm(
        get_test_config=get_test_config,
        model_id=model_id,
        temperature=temperature,
    )
    return create_llm_as_judge(
        prompt=prompt,
        judge=judge,
        feedback_key=feedback_key,
        **kwargs,
    )
