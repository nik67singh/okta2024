from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from a2a.types import AgentCard
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from agent_core.graph.graph_builder import (
    after_human_input,
    after_reasoner_think,
    after_skill_execution,
)
from agent_core.graph.nodes.human_input import HumanInputNode
from agent_core.graph.nodes.load_skill import LoadSkillNode
from agent_core.graph.nodes.model_node import ModelNode
from agent_core.graph.nodes.reasoner import ReasonerThinkNode
from agent_core.graph.skill_subgraph import build_skill_execution_subgraph
from agent_core.graph.state import AgentState
from agent_core.services.a2a.client import (
    A2AClient,
    A2ACompleted,
    A2AInterrupted,
)
from agent_core.services.skills.topic_classifier import TopicClassifier

QUESTION = "Book my trip.\nKeep this request exact."
REASONER_QUERY = "Book a trip for Friday."
CARD = AgentCard(name="Remote")


@pytest.fixture
def a2a_setup(monkeypatch):
    skill = {
        "skill_id": "travel",
        "skill_name": "Travel",
        "skill_type": "a2a",
        "system_prompt_name": "must-not-load",
        "a2a_config": {
            "agent_card_url": "https://remote.example/card",
            "request_auth": {"method": "none"},
            "agent_card_auth": {"method": "none"},
        },
        "guardrail_config": {"pii_policy": "allow"},
    }
    classify = AsyncMock(return_value={"category": "allowed"})
    monkeypatch.setattr(TopicClassifier, "classify", classify)
    container = SimpleNamespace(
        registry=SimpleNamespace(get_skill_config=AsyncMock(return_value=skill)),
        loader=Mock(),
        guardrails=SimpleNamespace(check_pii=AsyncMock()),
        auth0_token_manager=Mock(),
        mcp_session_pool=Mock(),
        a2a_client=AsyncMock(),
    )
    return container, skill, classify


def initial_state():
    return {
        "question": QUESTION,
        "resolved_request": "Do not send this resolved request",
        "_reasoner_skill_query": REASONER_QUERY,
        "router_result": {"skill_id": "travel", "skill_name": "Travel"},
        "session_id": "a2a-test",
        "is_fast_path": True,
        "messages": [HumanMessage(content=QUESTION)],
        "last_turn_tool_calls": [],
        "skill_blocked": None,
        "skill_status": None,
        "skill_tool_configs": None,
        "pending_hitl": None,
    }


def compile_outer_graph(container, *, reasoner=False):
    outer = StateGraph(AgentState)
    outer.add_node("skill_execution", build_skill_execution_subgraph(container))
    outer.add_node("human_input", HumanInputNode())
    if reasoner:
        outer.add_node("reasoner_think", ReasonerThinkNode())
        outer.add_conditional_edges(
            "reasoner_think",
            after_reasoner_think,
            {"skill_execution": "skill_execution", "postprocess": END},
        )
    outer.add_edge(START, "reasoner_think" if reasoner else "skill_execution")
    outer.add_conditional_edges(
        "skill_execution",
        after_skill_execution,
        {
            "human_input": "human_input",
            "postprocess": END,
            "reasoner_think": "reasoner_think" if reasoner else END,
        },
    )
    outer.add_conditional_edges(
        "human_input",
        after_human_input,
        {
            "skill_execution": "skill_execution",
            "followup_check": END,
            "intent_check": END,
        },
    )
    return outer.compile(
        checkpointer=MemorySaver(serde=JsonPlusSerializer(pickle_fallback=True))
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "skill_ids",
    [
        pytest.param(("travel", "local"), id="a2a-local"),
        pytest.param(("local", "travel"), id="local-a2a"),
        pytest.param(("travel", "expenses"), id="two-a2a-skills"),
        pytest.param(("travel", "travel"), id="same-a2a-skill-twice"),
    ],
)
@pytest.mark.parametrize("interruption", [None, "input_required"])
async def test_reasoner_executes_both_skill_requests(a2a_setup, monkeypatch, skill_ids, interruption):
    from agent_core.graph.nodes import model_node, reasoner

    container, travel, _ = a2a_setup
    local_tool = Mock()
    local_tool.name = "lookup_local"
    local_tool.metadata = {}
    local_tool.ainvoke = AsyncMock(return_value="LOCAL_RESULT")
    skills = {
        "travel": travel,
        "expenses": {
            **travel,
            "skill_id": "expenses",
            "skill_name": "Expenses",
            "a2a_config": {**travel["a2a_config"], "agent_card_url": "https://expenses.example"},
        },
        "local": {
            "skill_id": "local",
            "skill_name": "Local",
            "skill_type": "action",
            "system_prompt_name": "local-test-prompt",
            "guardrail_config": {"pii_policy": "allow"},
            "tools": [{"tool_name": "lookup_local", "hitl_rules": []}],
        },
    }
    container.registry.get_skill_config.side_effect = lambda skill_id: skills[skill_id]
    container.loader.load_prompt_with_model = AsyncMock(return_value=("Local instructions", None))
    container.loader.load_tools_with_server_map = AsyncMock(return_value=([local_tool], {}, []))
    monkeypatch.setattr(ModelNode, "_get_llm_and_tools", AsyncMock(return_value=(Mock(), [local_tool])))
    local_response = AsyncMock(side_effect=[
        AIMessage(content="", tool_calls=[{
            "name": "lookup_local", "args": {"query": "local lookup"}, "id": "local-call",
        }]),
        AIMessage(content="LOCAL_RESULT"),
    ])
    monkeypatch.setattr(model_node, "astream_to_message", local_response)
    monkeypatch.setattr(reasoner, "get_reasoner_llm", AsyncMock(return_value=Mock()))
    monkeypatch.setattr(reasoner, "_get_max_reasoner_steps", lambda: 10)
    requests = [(skill_id, f"request {index} for {skill_id}") for index, skill_id in enumerate(skill_ids)]
    reasoner_response = AsyncMock(side_effect=[
        AIMessage(content="Run both requests", tool_calls=[
            {"name": skills[skill_id]["skill_name"].lower(), "args": {"query": query}, "id": f"call-{index}"}
            for index, (skill_id, query) in enumerate(requests)
        ]),
        AIMessage(content="Both requests completed."),
    ])
    monkeypatch.setattr(reasoner, "astream_to_message", reasoner_response)
    remote_requests = [(skill_id, query) for skill_id, query in requests if skill_id != "local"]
    responses = []
    expected_calls = []
    contexts = {}
    for index, (skill_id, query) in enumerate(remote_requests):
        context_id = f"context-{skill_id}"
        expected_calls.append((query, skill_id, None, contexts.get(skill_id)))
        if index == 0 and interruption:
            responses.append(A2AInterrupted("Remote question", f"task-{skill_id}", context_id, interruption))
            expected_calls.append(("Friday", skill_id, f"task-{skill_id}", context_id))
        responses.append(A2ACompleted(f"{skill_id}: {query}", context_id))
        contexts[skill_id] = context_id
    container.a2a_client.send_message.side_effect = responses
    graph = compile_outer_graph(container, reasoner=True)
    config = {"configurable": {"thread_id": "two-skill-requests", "__access_token": "user-token"}}
    done = await graph.ainvoke({
        **initial_state(),
        "is_fast_path": False,
        "router_result": {"admitted_skills": list(skills.values())},
    }, config)

    if interruption:
        remote_index = next(index for index, skill_id in enumerate(skill_ids) if skill_id != "local")
        assert done["active_skill"]["skill_id"] == skill_ids[remote_index]
        assert done["__interrupt__"][0].value["type"] == "ask_user"
        assert len(done.get("reasoning_steps") or []) == remote_index
        assert len(done.get("pending_skill_queue") or []) == 1 - remote_index
        assert not done.get("final_answer")
        reasoner_response.assert_awaited_once()
        container.a2a_client.send_message.assert_awaited_once()
        assert local_tool.ainvoke.await_count == remote_index
        done = await graph.ainvoke(Command(resume={"message": "Friday"}), config)

    assert done["final_answer"] == "Both requests completed."
    assert done["question"] == QUESTION
    assert done["messages"][0].content == QUESTION
    assert not done.get("pending_skill_queue")
    assert not done.get("pending_hitl")
    assert not done.get("__interrupt__")
    assert reasoner_response.await_count == 2
    steps = done["reasoning_steps"]
    assert len({step["step_id"] for step in steps}) == 2
    assert [(step["skill"], step["input"]["query"], step["result"], step["status"]) for step in steps] == [
        (skills[skill_id]["skill_name"], query, "LOCAL_RESULT" if skill_id == "local" else f"{skill_id}: {query}", "success")
        for skill_id, query in requests
    ]
    assert [call.args[0] for call in container.registry.get_skill_config.await_args_list] == list(skill_ids)
    calls = container.a2a_client.send_message.await_args_list
    assert [(call.args[0], call.args[2]["skill_id"], call.kwargs["task_id"], call.kwargs["context_id"]) for call in calls] == expected_calls
    assert done["a2a_contexts"] == contexts
    for call in calls:
        skill_id = call.args[2]["skill_id"]
        assert call.args[1] == skills[skill_id]["a2a_config"]
        assert call.args[2]["access_token"] == "user-token"
    if "local" in skill_ids:
        local_tool.ainvoke.assert_awaited_once()
        assert local_tool.ainvoke.call_args.args[0] == {
            "type": "tool_call", "name": "lookup_local", "args": {"query": "local lookup"}, "id": "local-call",
        }
        assert local_response.await_count == 2
    else:
        local_tool.ainvoke.assert_not_awaited()
        local_response.assert_not_awaited()
        assert container.loader.mock_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("entry_mode", ["reasoner", "fast", "resume"])
@pytest.mark.parametrize(
    "outcome",
    [
        A2ACompleted("Booked for Friday.", "context"),
        A2AInterrupted("Which date?", "task", "context", "input_required"),
        TimeoutError("A2A_TIMEOUT"),
    ],
)
async def test_a2a_send_span_records_actual_message_under_node(
    monkeypatch, entry_mode, outcome
):
    import json

    from a2a.types import Message, Part, StreamResponse, Task, TaskState, TaskStatus
    from langchain_core.tracers.langchain import LangChainTracer
    from langsmith import get_current_run_tree, tracing_context

    from agent_core.graph.nodes.a2a_node import A2ANode
    from agent_core.services.a2a import client as module

    spans = []

    async def complete(request):
        spans.append(get_current_run_tree())
        if isinstance(outcome, TimeoutError):
            raise outcome
        if isinstance(outcome, A2ACompleted):
            yield StreamResponse(
                message=Message(parts=[Part(text=outcome.content)], context_id=outcome.context_id)
            )
            return
        state = (
            TaskState.TASK_STATE_INPUT_REQUIRED
            if outcome.state == "input_required"
            else TaskState.TASK_STATE_AUTH_REQUIRED
        )
        yield StreamResponse(task=Task(
            id=outcome.task_id,
            context_id=outcome.context_id,
            status=TaskStatus(state=state, message=Message(parts=[Part(text=outcome.question)])),
        ))

    sdk = AsyncMock()
    sdk.send_message = complete
    monkeypatch.setattr(module, "create_client", AsyncMock(return_value=sdk))
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(A2AClient, "get_agent_card", AsyncMock(return_value=CARD))
    client = A2AClient(auth_resolver=AsyncMock())
    graph = StateGraph(AgentState)
    graph.add_node("a2a_node", A2ANode(client))
    graph.add_edge(START, "a2a_node")
    graph.add_edge("a2a_node", END)
    app = graph.compile()
    state = {
        **initial_state(),
        "active_skill": {"skill_id": "travel"},
        "a2a_config": {
            "agent_card_url": "https://remote.example/card",
            "request_auth": {"method": "none"},
            "agent_card_auth": {"method": "none"},
        },
        "is_fast_path": entry_mode == "fast",
    }
    if entry_mode == "fast":
        state["_reasoner_skill_query"] = None
    elif entry_mode == "resume":
        state["subgraph_entry_action"] = "resume"
        state["pending_hitl"] = {
            "kind": "a2a_input",
            "status": "answered",
            "a2a_task_id": "task",
            "a2a_context_id": "context",
            "resume_text": "Friday",
        }
    tracing_client = Mock()
    tracer = LangChainTracer(client=tracing_client)
    with tracing_context(enabled="local"):
        result = await app.ainvoke(
            state,
            {
                "callbacks": [tracer],
                "configurable": {
                    "thread_id": "a2a-tracing",
                    "__access_token": "user-token",
                },
            },
        )

    assert len(spans) == 1
    span = spans[0]
    node_run = next(
        call.kwargs
        for call in tracing_client.create_run.call_args_list
        if call.kwargs.get("name") == "a2a_node"
    )
    assert span.parent_run_id == node_run["id"]
    assert node_run["inputs"]["messages"][0].content == QUESTION
    expected_text = {"reasoner": REASONER_QUERY, "fast": QUESTION, "resume": "Friday"}[
        entry_mode
    ]
    assert span.inputs["messages"] == [{"role": "user", "content": expected_text}]
    assert span.inputs["task_id"] == ("task" if entry_mode == "resume" else None)
    assert span.inputs["context_id"] == ("context" if entry_mode == "resume" else None)
    assert "user-token" not in json.dumps(span.inputs)
    assert "user_context" not in span.inputs
    assert "skill_config" not in span.inputs
    assert result["question"] == QUESTION
    assert result["messages"][0].content == QUESTION
    assert state["messages"][0].content == QUESTION
    if isinstance(outcome, TimeoutError):
        assert "A2A_TIMEOUT" in span.error
        assert not span.outputs
        assert result["skill_status"] == "error"
    else:
        expected_content = (
            outcome.question if isinstance(outcome, A2AInterrupted) else outcome.content
        )
        assert span.outputs["messages"] == [
            {"role": "assistant", "content": expected_content}
        ]
        assert span.outputs["state"] == (
            outcome.state if isinstance(outcome, A2AInterrupted) else "completed"
        )
        assert span.outputs["context_id"] == "context"


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel_fails", [False, True])
async def test_auth_required_fails_closed_and_releases_remote_task(a2a_setup, cancel_fails):
    container, skill, _ = a2a_setup
    container.a2a_client.send_message.side_effect = [
        A2AInterrupted("Sign in to the travel system", "task", "context", "auth_required"),
        RuntimeError("cancel failed") if cancel_fails else None,
    ]
    graph = compile_outer_graph(container)

    done = await graph.ainvoke(
        initial_state(), {"configurable": {"thread_id": f"a2a-auth-{cancel_fails}"}}
    )

    # No pause, no approval card, and nothing in-band beyond releasing the task.
    assert not done.get("__interrupt__")
    assert not done["pending_hitl"]
    calls = container.a2a_client.send_message.await_args_list
    assert len(calls) == 2
    assert calls[1].args[0] == ""
    assert calls[1].args[1] == skill["a2a_config"]
    assert calls[1].kwargs == {"task_id": "task", "cancel": True}
    assert done["skill_status"] == "unauthorized"
    assert done["final_answer"] == "The remote agent needs additional authorization that I can't provide yet."
    assert done["a2a_contexts"] == {"travel": "context"}
    assert done["last_turn_tool_calls"] == []
    assert container.loader.mock_calls == []


@pytest.mark.asyncio
async def test_input_required_pauses_as_plain_question_without_card(a2a_setup):
    container, _, _ = a2a_setup
    question = 'What date(s) would you like to book PTO for? For example: "October 14 through October 18".'
    container.a2a_client.send_message.return_value = A2AInterrupted(
        question, "task", "context", "input_required"
    )
    graph = compile_outer_graph(container)

    paused = await graph.ainvoke(
        initial_state(), {"configurable": {"thread_id": "a2a-input-card"}}
    )

    # Form-less ask_user payload: the client renders it as a chat message, not a card.
    assert paused["__interrupt__"][0].value == {"type": "ask_user", "question": question}
    assert paused["pending_hitl"]["kind"] == "a2a_input"
    assert paused["pending_hitl"]["status"] == "awaiting"
    assert paused["pending_hitl"]["a2a_task_id"] == "task"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer", ["October 14 through October 18", "yes", "approve", "no", "reject"]
)
async def test_input_required_answer_is_forwarded_verbatim(a2a_setup, answer):
    container, skill, _ = a2a_setup
    container.a2a_client.send_message.side_effect = [
        A2AInterrupted("Which dates?", "task", "context", "input_required"),
        A2ACompleted("Booked."),
    ]
    graph = compile_outer_graph(container)
    config = {"configurable": {"thread_id": f"a2a-input-{answer}"}}
    await graph.ainvoke(initial_state(), config)

    completed = await graph.ainvoke(Command(resume={"message": answer}), config)

    # Decision words are answers here, not approve/reject: nothing is cancelled.
    calls = container.a2a_client.send_message.await_args_list
    assert not any(call.kwargs.get("cancel") for call in calls)
    assert len(calls) == 2
    continuation = calls[1]
    assert continuation.args[0] == answer
    assert continuation.kwargs["task_id"] == "task"
    assert continuation.kwargs["context_id"] == "context"
    assert completed["final_answer"] == "Booked."
    assert completed["skill_status"] == "success"
    assert not completed["pending_hitl"]
    assert completed["messages"][-2].content == "Which dates?"
    assert completed["messages"][-2].response_metadata["hitl_kind"] == "a2a_input"
    assert completed["messages"][-1].content == answer


@pytest.mark.asyncio
@pytest.mark.parametrize("resume", [{"message": "cancel"}, {"action": "cancel"}])
async def test_input_required_cancel_closes_remote_task(a2a_setup, resume):
    container, _, _ = a2a_setup
    container.a2a_client.send_message.return_value = A2AInterrupted(
        "Which dates?", "task", "context", "input_required"
    )
    graph = compile_outer_graph(container)
    config = {"configurable": {"thread_id": f"a2a-input-cancel-{sorted(resume)[0]}"}}
    await graph.ainvoke(initial_state(), config)

    completed = await graph.ainvoke(Command(resume=resume), config)

    assert container.a2a_client.send_message.await_count == 2
    assert completed["skill_status"] == "rejected"
    assert container.a2a_client.send_message.call_args.kwargs == {"task_id": "task", "cancel": True}
    assert not completed["pending_hitl"]
    assert "chose not to continue" in completed["messages"][-1].content


@pytest.mark.asyncio
async def test_input_required_reply_is_masked_before_continuation(a2a_setup):
    container, skill, _ = a2a_setup
    skill["guardrail_config"] = {"pii_policy": "mask-and-log", "pii_entities": ["EMAIL_ADDRESS"]}
    container.guardrails.check_pii.side_effect = lambda text, *_: SimpleNamespace(
        passed=True,
        modified_content=text.replace("user@example.com", "[EMAIL_ADDRESS]")
        if "user@example.com" in text
        else None,
    )
    container.a2a_client.send_message.side_effect = [
        A2AInterrupted("Where should I send the itinerary?", "task", "context", "input_required"),
        A2ACompleted("Sent."),
    ]
    graph = compile_outer_graph(container)
    config = {"configurable": {"thread_id": "a2a-input-masked"}}
    await graph.ainvoke(initial_state(), config)

    completed = await graph.ainvoke(Command(resume={"message": "To user@example.com"}), config)

    continuation = container.a2a_client.send_message.await_args_list[1]
    assert continuation.args[0] == "To [EMAIL_ADDRESS]"
    assert continuation.kwargs["task_id"] == "task"
    assert container.guardrails.check_pii.await_args_list[-1].args == (
        "To user@example.com", "mask-and-log", ["EMAIL_ADDRESS"],
    )
    assert completed["final_answer"] == "Sent."


@pytest.mark.asyncio
async def test_input_required_reply_with_blocked_pii_cancels_remote_task(a2a_setup):
    container, skill, _ = a2a_setup
    skill["guardrail_config"] = {"pii_policy": "block"}
    container.guardrails.check_pii.side_effect = lambda text, *_: SimpleNamespace(
        passed="123-45-6789" not in text, modified_content=None
    )
    container.a2a_client.send_message.side_effect = [
        A2AInterrupted("What is your employee ID?", "task", "context", "input_required"),
        None,
    ]
    graph = compile_outer_graph(container)
    config = {"configurable": {"thread_id": "a2a-input-pii-blocked"}}
    await graph.ainvoke(initial_state(), config)

    completed = await graph.ainvoke(Command(resume={"message": "My SSN is 123-45-6789"}), config)

    calls = container.a2a_client.send_message.await_args_list
    assert len(calls) == 2
    assert "123-45-6789" not in calls[1].args[0]
    assert calls[1].kwargs == {"task_id": "task", "cancel": True}
    assert completed["final_answer"] == (
        "I cannot process this request because it contains sensitive personal information."
    )
    assert completed["skill_status"] == "blocked"
    assert not completed["pending_hitl"]


@pytest.mark.asyncio
async def test_input_required_reply_skips_pii_check_when_policy_allows(a2a_setup):
    container, _, _ = a2a_setup
    container.a2a_client.send_message.side_effect = [
        A2AInterrupted("Which dates?", "task", "context", "input_required"),
        A2ACompleted("Booked."),
    ]
    graph = compile_outer_graph(container)
    config = {"configurable": {"thread_id": "a2a-input-pii-allow"}}
    await graph.ainvoke(initial_state(), config)

    await graph.ainvoke(Command(resume={"message": "Friday"}), config)

    container.guardrails.check_pii.assert_not_awaited()
    assert container.a2a_client.send_message.await_args_list[1].args[0] == "Friday"


@pytest.mark.asyncio
async def test_input_required_blank_reply_re_pauses_without_calling_remote(a2a_setup):
    container, _, _ = a2a_setup
    container.a2a_client.send_message.return_value = A2AInterrupted(
        "Which dates?", "task", "context", "input_required"
    )
    graph = compile_outer_graph(container)
    config = {"configurable": {"thread_id": "a2a-input-blank"}}
    await graph.ainvoke(initial_state(), config)

    still_paused = await graph.ainvoke(Command(resume={"message": "   "}), config)

    assert still_paused["__interrupt__"][0].value["type"] == "ask_user"
    container.a2a_client.send_message.assert_awaited_once()


@pytest.mark.asyncio
async def test_reasoner_path_records_a_step_and_leaves_the_turn_open(a2a_setup):
    container, _, _ = a2a_setup
    container.a2a_client.send_message.return_value = A2ACompleted("24 hours")
    graph = compile_outer_graph(container)
    queued = {
        "router_result": {"skill_id": "kota", "skill_name": "Kota"},
        "tool_call_info": {"tool_name": "kota", "args": {"query": "VPN is down"}},
        "query": "VPN is down",
        "step_id": "rs_2",
    }

    done = await graph.ainvoke(
        {
            **initial_state(),
            "is_fast_path": False,
            "_reasoner_step_id": "rs_1",
            "_reasoner_dispatch_head": [queued],
            # A retrieval skill that ran earlier this turn: its messages are still here.
            "skill_messages": [
                SystemMessage(content="kb prompt", response_metadata={"source_docs": [{"uri": "https://kb/doc"}]}),
                AIMessage(content="earlier skill answer"),
            ],
        },
        {"configurable": {"thread_id": "a2a-reasoner-path"}},
    )

    # final_answer is after_reasoner_think's "turn is done" signal: a skill that
    # sets it drops every skill still queued behind it. Only collect_result may
    # publish it (fast path); on the reasoner path the answer is a step.
    assert not done.get("final_answer")
    assert [(s["step_id"], s["result"], s["status"]) for s in done["reasoning_steps"]] == [
        ("rs_1", "24 hours", "success")
    ]
    # The earlier skill's sources are not attributed to the remote answer.
    assert done["reasoning_steps"][0]["sources"] == []
    # The queued skill is still dispatched rather than cut off.
    [send] = after_reasoner_think(done)
    assert send.node == "skill_execution"
    assert send.arg["router_result"] == queued["router_result"]


@pytest.mark.asyncio
async def test_load_a2a_skill_masks_question_before_delegation(a2a_setup):
    container, skill, _ = a2a_setup
    skill["guardrail_config"] = {
        "pii_policy": "mask",
        "pii_entities": ["EMAIL_ADDRESS"],
    }
    container.guardrails.check_pii.return_value = SimpleNamespace(
        passed=True,
        modified_content="Contact [EMAIL_ADDRESS]",
    )
    state = initial_state()
    state["question"] = "Contact user@example.com"
    del state["_reasoner_skill_query"]
    loaded = await LoadSkillNode(
        container.registry, container.loader, container.guardrails
    )(state)

    assert loaded["current_skill_type"] == "a2a"
    assert loaded["question"] == "Contact [EMAIL_ADDRESS]"
    container.guardrails.check_pii.assert_awaited_once_with(
        "Contact user@example.com",
        "mask",
        ["EMAIL_ADDRESS"],
    )
    assert container.loader.mock_calls == []


@pytest.mark.asyncio
async def test_reasoner_query_is_masked_before_remote_dispatch(a2a_setup):
    container, skill, _ = a2a_setup
    skill["guardrail_config"] = {"pii_policy": "mask-and-log"}
    container.guardrails.check_pii.side_effect = lambda text, *_: SimpleNamespace(
        passed=True,
        modified_content=text.replace("user@example.com", "[EMAIL_ADDRESS]")
        if "user@example.com" in text
        else None,
    )
    container.a2a_client.send_message.return_value = A2ACompleted("Booked.")
    graph = compile_outer_graph(container)

    await graph.ainvoke(
        {
            **initial_state(),
            "question": "Book my trip",
            "_reasoner_skill_query": "Book a trip for user@example.com",
        },
        {"configurable": {"thread_id": "a2a-masked-reasoner-query"}},
    )

    assert container.a2a_client.send_message.await_args.args[0] == "Book a trip for [EMAIL_ADDRESS]"


@pytest.mark.asyncio
async def test_pii_in_reasoner_query_blocks_remote_dispatch(a2a_setup):
    container, skill, _ = a2a_setup
    skill["guardrail_config"] = {"pii_policy": "block"}
    container.guardrails.check_pii.side_effect = lambda text, *_: SimpleNamespace(
        passed=text != REASONER_QUERY, modified_content=None
    )
    loaded = await LoadSkillNode(
        container.registry, container.loader, container.guardrails
    )(initial_state())

    assert loaded["skill_blocked"] is True
    assert "a2a_config" not in loaded
    container.a2a_client.send_message.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("policy", ["topic", "pii"])
async def test_load_a2a_skill_blocks_before_remote_dispatch(a2a_setup, policy):
    container, skill, classify = a2a_setup
    if policy == "topic":
        classify.return_value = {"category": "blocked", "matched_topic": "restricted"}
        skill["escalation_rule"] = {
            "rules": [
                {
                    "type": "escalation_message",
                    "topics": ["restricted"],
                    "message": "Topic denied.",
                }
            ]
        }
        expected = "Topic denied."
    else:
        skill["guardrail_config"] = {"pii_policy": "block"}
        container.guardrails.check_pii.return_value = SimpleNamespace(passed=False)
        expected = "I cannot process this request because it contains sensitive personal information."
    loaded = await LoadSkillNode(
        container.registry, container.loader, container.guardrails
    )(initial_state())

    assert loaded["skill_blocked"] is True
    assert loaded["final_answer"] == expected
    assert loaded["subgraph_entry_action"] == "fresh"
    assert "a2a_config" not in loaded
    container.a2a_client.send_message.assert_not_awaited()
    assert container.loader.mock_calls == []
