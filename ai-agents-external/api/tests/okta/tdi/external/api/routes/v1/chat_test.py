from langchain_core.messages import AIMessage

from okta.tdi.external.api.routes.v1.chat import ChatResponse
from okta.tdi.external.common.agent.state import ChatOutputState


def test_chat_response_from_agent_state():
    state = ChatOutputState(
        output_messages=[AIMessage("AI message")],
        session_id="123",
        identity_ref_id="456"
    )

    response = ChatResponse.from_state(state, {"extra_key": "extra_value"})

    assert response.messages == ["AI message"]
    assert response.session_id == "123"
    assert response.metadata["identity_ref_id"] == "456"
    assert response.metadata["extra_key"] == "extra_value"
