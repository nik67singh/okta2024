import inspect
import typing

from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import add_messages

from okta.tdi.external.common.agent.state import merge_mapped_messages, ChatAgentState, ChatInputState, ChatOutputState, \
    MessageMetadata, messages_to_text, IntentState


def test_merge_mapped_values():
    left = {
        "key1": [1, 2],
        "key2": [3]
    }
    right = {
        "key2": [4],
        "key3": [5]
    }
    merged = merge_mapped_messages(left, right)
    assert merged == {
        "key1": [1, 2],
        "key2": [3, 4],
        "key3": [5]
    }


def test_state_fields_annotated_with_add_messages():
    annotated_fields = ["output_messages", "thread_messages", "data_messages", "run_messages"]
    annotations = inspect.get_annotations(ChatAgentState)
    for it in annotated_fields:
        assert it in annotations, f"{it} must be annotated field"
        assert typing.get_origin(annotations[it]) is typing.Annotated, f"{it} must have Annotated origin"
        assert add_messages in typing.get_args(annotations[it])[1:], f"{it} must be annotated with add_messages"
    state = ChatAgentState(input_message=HumanMessage(content="Hello AI"))
    # check default factory is in place
    assert isinstance(state.output_messages, list)
    assert isinstance(state.thread_messages, list)
    assert isinstance(state.data_messages, list)
    assert isinstance(state.run_messages, list)


def test_message_metadata():
    meta = MessageMetadata(lang="en", run_id="run-1", thread_id="thread-2",
                           intent=IntentState(intent_type="question", topic="topic 1", is_follow_up=True))
    message = AIMessage(content="Hello human")
    meta.apply(message)

    assert MessageMetadata.is_follow_up_of(message)
    assert MessageMetadata.run_id_of(message) == "run-1"
    assert MessageMetadata.topic_of(message) == "topic 1"

    msg_meta = MessageMetadata.of(message)
    assert msg_meta.lang == meta.lang
    assert msg_meta.run_id == meta.run_id
    assert msg_meta.thread_id == meta.thread_id
    assert msg_meta.intent == meta.intent


def test_message_metadata_from_state():
    state = ChatAgentState(
        lang="en",
        input_message=HumanMessage(content="Hello AI"),
        intent=IntentState(intent_type="action", is_follow_up=False)
    )
    run_config = RunnableConfig(metadata={"run_id": "run-123", "thread_id": "thread-456"})
    meta = MessageMetadata.from_state(state, run_config)
    assert meta.lang == state.lang
    assert meta.run_id == run_config["metadata"]["run_id"]
    assert meta.thread_id == run_config["metadata"]["thread_id"]
    assert meta.intent == state.intent


def test_chat_state_composition():
    agent_schema = ChatAgentState.model_json_schema()
    input_schema = ChatInputState.model_json_schema()
    output_schema = ChatOutputState.model_json_schema()
    assert all([key in agent_schema["properties"] for key in input_schema["properties"].keys()])
    assert all([key in agent_schema["properties"] for key in output_schema["properties"].keys()])


def test_intent_messages():

    # tuple: content, intent_type, topic, is_follow_up
    def populate_state(state: ChatAgentState, run_id: str, messages: list[tuple[str, str, str, bool]]):
        for m in messages:
            meta = MessageMetadata(thread_id="123", run_id=run_id,
                                   intent=IntentState(intent_type=m[1], topic=m[2], is_follow_up=m[3]))
            hm = HumanMessage(content=m[0])
            am = AIMessage(content="I am AI")
            meta.apply(hm)
            meta.apply(am)
            state.thread_messages.append(hm)
            state.thread_messages.append(am)

    state = ChatAgentState(
        lang="en",
        input_message=HumanMessage(content="Message N"),
        intent=IntentState(intent_type="question", topic="topic 1", is_follow_up=True)
    )
    populate_state(state, "run-1", [("Message 1", "question", "topic 1", False)])
    populate_state(state, "run-2", [("Message 2", "action", "topic 1", True)])
    populate_state(state, "run-3", [("Message 3", "question", "topic 2", False)])
    populate_state(state, "run-4", [("Message 4", "question", "topic 2", True)])
    populate_state(state, "run-5", [("Message 5", "question", "topic 1", True)])

    intent_messages = state.intent_messages()
    assert len(intent_messages) == 6
    assert intent_messages[0].content == "Message 1"
    assert isinstance(intent_messages[1], AIMessage)
    assert intent_messages[2].content == "Message 2"
    assert isinstance(intent_messages[3], AIMessage)
    assert intent_messages[4].content == "Message 5"
    assert isinstance(intent_messages[5], AIMessage)

    state.intent = IntentState(intent_type="question", topic="topic 2", is_follow_up=True)
    intent_messages = state.intent_messages()
    assert len(intent_messages) == 4
    assert intent_messages[0].content == "Message 3"
    assert isinstance(intent_messages[1], AIMessage)
    assert intent_messages[2].content == "Message 4"
    assert isinstance(intent_messages[3], AIMessage)


def test_lookback_messages():
    state = ChatAgentState(
        input_message=HumanMessage(content="input"),
        thread_messages=[AIMessage(content=str(i)) for i in range(10)]
    )
    meta = MessageMetadata(run_id="1")
    for it in state.thread_messages[:5]:
        meta.apply(it)
    meta = MessageMetadata(run_id="2")
    for it in state.thread_messages[5:]:
        meta.apply(it)
    assert len(state.lookback_messages(runs=-1, limit=100)) == 0
    assert len(state.lookback_messages(runs=0, limit=100)) == 0
    assert len(state.lookback_messages(runs=10, limit=0)) == 0
    assert len(state.lookback_messages(runs=-1, limit=-1)) == 0
    assert len(state.lookback_messages(runs=1, limit=1)) == 1
    assert len(state.lookback_messages(runs=1, limit=100)) == 5
    assert len(state.lookback_messages(runs=2, limit=100)) == 10
    assert state.lookback_messages(runs=1, limit=3)[0].content == "7"
    assert state.lookback_messages(runs=1, limit=3)[1].content == "8"
    assert state.lookback_messages(runs=1, limit=3)[2].content == "9"


def test_messages_to_text():
    messages = [
        HumanMessage(content="ABC"),
        AIMessage(content="XYZ")
    ]
    assert messages_to_text(messages, prefix_type=False) == "ABC\nXYZ"
    assert messages_to_text(messages, prefix_type=True) == "human: ABC\nai: XYZ"


def test_state_update_dict():
    state_dict = ChatAgentState(
        verbose=True,
        output_messages=[AIMessage(content="ABC"), HumanMessage(content="XYZ")],
        stream_enabled=False,  # same as default but explicitly set
        error_message=None,
        intent=IntentState(intent_type="question", topic="topic 1", is_follow_up=False)
    ).log_if_verbose("A1B1").update_dict()
    assert len(state_dict) == 6
    assert "output_messages" in state_dict and len(state_dict["output_messages"]) == 2
    assert state_dict["output_messages"][1].content == "XYZ"
    assert "log_messages" in state_dict and len(state_dict["log_messages"]) == 1
    assert state_dict["log_messages"][0].content == "A1B1"
    assert "stream_enabled" in state_dict and state_dict["stream_enabled"] is False
    assert "error_message" in state_dict and state_dict["error_message"] is None
    assert "intent" in state_dict and state_dict["intent"].intent_type == "question"


def test_log_if_verbose():
    state = ChatAgentState(verbose=True).log_if_verbose("This is a log message")
    assert len(state.log_messages) == 1
    assert state.log_messages[0].content == "This is a log message"

    state = ChatAgentState(verbose=False).log_if_verbose("This log message should not be added")
    assert len(state.log_messages) == 0
