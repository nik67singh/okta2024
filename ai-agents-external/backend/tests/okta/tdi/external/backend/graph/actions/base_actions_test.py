import pytest
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.runnables import RunnableConfig

from okta.tdi.external.backend.graph.actions.base_actions import consolidate
from okta.tdi.external.common.agent.state import ChatAgentState, IntentState, MessageMetadata


@pytest.mark.asyncio
async def test_consolidate():
    run_config = RunnableConfig(metadata={"run_id": "run-123", "thread_id": "thread-456"})
    state = ChatAgentState(
        lang="en",
        input_message=HumanMessage(content="Hello AI"),
        intent=IntentState(intent_type="action", topic="VPN", is_follow_up=False),
        run_messages=[AIMessage(content="I am AI")],
        thread_messages=[HumanMessage("Hello from another run"), AIMessage(content="I am AI in another run")]
    )
    added_state = await consolidate(state, run_config)
    assert "thread_messages" in added_state
    assert len(added_state["thread_messages"]) == 2
    for msg in added_state["thread_messages"]:
        meta = MessageMetadata.of(msg)
        assert meta.run_id == "run-123"
        assert meta.thread_id == "thread-456"
        assert meta.intent == state.intent
