"""Regression tests for adaptive-thinking UI text sanitization."""

from unittest.mock import patch

from agent_core.core.llm import _flush_thinking_buffer


def test_function_call_markup_is_not_pushed_to_thinking_ui() -> None:
    text = (
        "Let me search the knowledge base.\n"
        '<function_calls><invoke name="kendra_search">'
        '<parameter name="query">mid year check in</parameter>'
        "</invoke></function_calls>\n"
        "Let me review what came back."
    )

    with patch("agent_core.services.status.push_thinking_step") as push:
        remainder = _flush_thinking_buffer(
            text,
            "model_node",
            "thinking-1",
            final=True,
        )

    assert remainder == ""
    visible = " ".join(call.args[1] for call in push.call_args_list)
    assert "Let me search the knowledge base" in visible
    assert "Let me review what came back" in visible
    assert "function_calls" not in visible
    assert "invoke name" not in visible
    assert "parameter name" not in visible


def test_partial_function_call_markup_stays_buffered_until_closed() -> None:
    partial = 'Planning. <function_calls><invoke name="search">'

    with patch("agent_core.services.status.push_thinking_step") as push:
        remainder = _flush_thinking_buffer(
            partial,
            "model_node",
            "thinking-1",
            final=False,
        )

    visible = " ".join(call.args[1] for call in push.call_args_list)
    assert "Planning" in visible
    assert "function_calls" not in visible
    assert remainder.startswith("<function_calls>")