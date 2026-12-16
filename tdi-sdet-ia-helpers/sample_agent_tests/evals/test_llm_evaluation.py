"""LLM quality evaluation tests using openevals.

For each row in the CSV dataset, calls the agent via the call_agent fixture
and scores the response with an LLM-as-judge evaluator (correctness).

Required env vars:
  - LANGCHAIN_API_KEY          LangSmith API key for the evaluator LLM
  - LANGCHAIN_TRACING_V2=true  Enable LangSmith tracing (optional)
  - AGENT_KEY                  Which agent to test (from agents_config.json)
  - TEST_ENV                   dev | uat | prod
"""

from __future__ import annotations

import pytest
from openevals.llm import create_llm_as_judge
from openevals.prompts import CORRECTNESS_PROMPT

from tdi_ai_testing.types import AgentResponse

pytestmark = pytest.mark.openevals

_PASS_THRESHOLD = 0.7


async def test_llm_correctness(
    call_agent,
    eval_dataset: list[dict],
    agent_config,
) -> None:
    """Run correctness eval on every dataset row; assert all pass the threshold."""
    evaluator = create_llm_as_judge(
        prompt=CORRECTNESS_PROMPT,
        model=f"bedrock/{agent_config.bedrock_model_id}",
    )

    failures: list[str] = []
    for row in eval_dataset:
        question = row["input"]
        expected = row["expected_output"]

        response: AgentResponse = await call_agent(question)

        result = evaluator(
            inputs={"question": question},
            outputs={"answer": response.text},
            reference_outputs={"answer": expected},
        )
        score = result.get("score", 0)
        if score < _PASS_THRESHOLD:
            failures.append(
                f"Q: {question!r}\n"
                f"  expected: {expected!r}\n"
                f"  actual:   {response.text!r}\n"
                f"  score:    {score:.2f} (threshold {_PASS_THRESHOLD})\n"
                f"  comment:  {result.get('comment', '')}"
            )

    assert not failures, "Correctness eval failures:\n\n" + "\n\n".join(failures)
