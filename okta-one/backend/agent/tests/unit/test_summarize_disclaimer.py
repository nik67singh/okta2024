"""BTGAI-4126: the summarizer never sees appended disclaimers.

SummarizeNode feeds history to an LLM and persists the result as the running
summary, which has no disclaimer metadata to strip later. It must summarize
clean, same-id copies, and hand back the ORIGINAL retained messages so the
user-visible history keeps its disclaimers.
"""

from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent_core.graph.nodes.summarize import SummarizeNode


BLOCK = "**Disclaimer**  \nNot legal advice."


def _history() -> list:
    return [
        HumanMessage(content="q" * 300_000, id="h1"),  # forces past the fast-skip check
        AIMessage(content=f"Answer one.\n\n{BLOCK}", id="a1", response_metadata={"disclaimer_block": BLOCK}),
        HumanMessage(content="q2", id="h2"),
        AIMessage(content=f"Answer two.\n\n{BLOCK}", id="a2", response_metadata={"disclaimer_block": BLOCK}),
    ]


class _Summary:
    summary = "running summary"
    summarized_message_ids = {"h1", "a1"}
    last_summarized_message_id = "a1"


async def _run(messages: list):
    seen: dict = {}

    async def fake_summarize(msgs, **_):
        seen["input"] = msgs
        return type("R", (), {"messages": msgs[2:], "running_summary": _Summary()})()

    with patch("agent_core.graph.nodes.summarize.asummarize_messages", new=fake_summarize), \
         patch("agent_core.graph.nodes.summarize._get_or_create_llm", new=AsyncMock()), \
         patch("agent_core.graph.nodes.summarize.emit_metric"), \
         patch("agent_core.graph.nodes.summarize.push_thinking_step"):
        result = await SummarizeNode()({"messages": messages})
    return seen["input"], result


@pytest.mark.asyncio
async def test_summarizer_input_has_no_disclaimers_and_keeps_ids():
    summarizer_input, _ = await _run(_history())
    assert all("Not legal advice" not in m.content for m in summarizer_input)
    assert [m.id for m in summarizer_input] == ["h1", "a1", "h2", "a2"]
    assert summarizer_input[1].content == "Answer one."


@pytest.mark.asyncio
async def test_retained_messages_are_the_originals_with_disclaimers():
    history = _history()
    _, result = await _run(history)
    assert result["messages"] == history[2:]
    assert result["messages"][1].content.endswith(BLOCK)


@pytest.mark.asyncio
async def test_messages_without_a_block_are_passed_through_unchanged():
    history = [
        HumanMessage(content="q" * 300_000, id="h1"),
        AIMessage(content="Plain.", id="a1"),
        HumanMessage(content="q2", id="h2"),
    ]
    summarizer_input, _ = await _run(history)
    assert all(sent is original for sent, original in zip(summarizer_input, history))
