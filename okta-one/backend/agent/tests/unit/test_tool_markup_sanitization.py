"""Regression tests for internal tool protocol leakage into final answers."""

import pytest
from langchain_core.messages import AIMessage

from agent_core.graph.skill_subgraph import CollectResultNode
from agent_core.utils.text import strip_internal_tool_markup


def test_strip_internal_tool_markup_preserves_surrounding_answer() -> None:
    raw = (
        "I checked the policy.\n"
        '<function_calls><invoke name="kendra_search">'
        '<parameter name="query">mid year</parameter>'
        "</invoke></function_calls>\n"
        '<function_calls><function_results>{"content":"raw document"}'
        "</function_results></function_calls>\n"
        "The mid-year check-in happens in July."
    )

    cleaned = strip_internal_tool_markup(raw)

    assert cleaned == (
        "I checked the policy.\n\nThe mid-year check-in happens in July."
    )
    assert "function_calls" not in cleaned
    assert "raw document" not in cleaned


@pytest.mark.asyncio
async def test_collect_result_never_persists_internal_tool_markup() -> None:
    node = CollectResultNode()
    state = {
        "skill_messages": [
            AIMessage(
                content=(
                    '<function_calls><invoke name="search"></invoke>'
                    "</function_calls>\nFinal policy answer."
                )
            )
        ],
        "iteration_count": 1,
        "active_skill": {"skill_name": "People Team Knowledge"},
        "is_fast_path": True,
    }

    result = await node(state)

    assert result["final_answer"] == "Final policy answer."