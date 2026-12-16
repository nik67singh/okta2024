"""model_node must carry the conversation — and only the conversation — through
the whole ReAct loop.

Regression for trace 019fc330 (People Team ServiceNow skill):

    turn 1..n   user describes a pension-contribution discrepancy
    turn n+1    user says "open the case"
    iteration 0 model calls prepare_hr_case with a full description
                (it could see the pension thread) -> "ready_to_submit"
    iteration 1 model asks "what kind of case would you like to open?"
                and never calls submit_hr_case

The history injection is ephemeral — built onto a local copy inside
``ModelNode.__call__``, never persisted into ``skill_messages``. Gating it on
``iteration == 0`` therefore collapsed the iteration-1 window to
[system, raw question, own tool_call, tool_result]. With no history the model
could not see where its own tool arguments came from, so it disowned them
instead of acting on ``ready_to_submit``.

The injection is now unconditional but narrowed: prior turns are rebuilt as
bare Human/AI text by the shared ``conversation_history`` helper, so the
retrieval payload postprocess attaches to each answer (``sources`` /
``source_docs`` / ``status_trail``) never re-enters the window — that payload,
not the turns themselves, is what confused the model in BTGAI-2306.

The helper itself is tested in ``test_conversation_history.py``; these tests
cover how model_node wires it into the ReAct loop.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage


def _runtime():
    return SimpleNamespace(context={"user_info": "", "ref_id": "user-1", "user_id": "u@x.io"})


class _RecordingLLM:
    """Captures the message list model_node actually sends to the provider."""

    def __init__(self):
        self.seen: list = []

    def bind_tools(self, tools):
        return self

    async def astream(self, msgs, **_kwargs):
        self.seen = list(msgs)
        yield AIMessage(content="ok")


def _node_with(llm, monkeypatch):
    from agent_core.graph.nodes.model_node import ModelNode

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node._model_cache",
        {"servicenow-people": llm},
    )
    # EMF metrics need a configured namespace; irrelevant to this behaviour.
    monkeypatch.setattr("agent_core.graph.nodes.model_node.emit_metric", lambda *a, **k: None)
    tool = MagicMock()
    tool.name = "submit_hr_case"
    loader = MagicMock()
    loader.load_tools = AsyncMock(return_value=[tool])
    loader.load_prompt_with_model = AsyncMock(return_value=("sys", llm))
    return ModelNode(loader=loader)


def _mid_loop_state(**overrides) -> dict:
    """State as it looks on the SECOND model_node call: the prepare_hr_case
    tool_call and its ``ready_to_submit`` result are already in skill_messages.
    """
    state = {
        "active_skill": {
            "skill_id": "sk-1",
            "skill_name": "People Team ServiceNow",
            "system_prompt_name": "servicenow-people",
        },
        "current_skill_type": "action",
        "skill_tool_configs": [{"tool_id": "t1", "tool_name": "submit_hr_case"}],
        "skill_messages": [
            SystemMessage(content="You help Okta employees."),
            AIMessage(
                content="Let me get that started for you.",
                tool_calls=[{
                    "name": "prepare_hr_case",
                    "args": {"data": {"user_message": "pension contributions are lower than elected"}},
                    "id": "tc-1",
                }],
            ),
            ToolMessage(content='{"status":"ready_to_submit"}', tool_call_id="tc-1"),
        ],
        # Prior turns: where the pension context actually lives. The AIMessage
        # carries the retrieval payload postprocess attaches to every answer.
        "messages": [
            HumanMessage(content="my pension contributions look wrong on my payslip"),
            AIMessage(
                content="Employer contributions are set at your elected percentage.",
                response_metadata={
                    "sources": [{"title": "Pension Policy", "uri": "https://kb/pension"}],
                    "source_docs": [{"excerpt": "Employer match is 5% of base pay..."}],
                    "status_trail": [{"step": "searching knowledge base"}],
                },
            ),
            HumanMessage(content="open the case"),
        ],
        "question": "open the case",
        "iteration_count": 1,
    }
    state.update(overrides)
    return state


@pytest.mark.asyncio
async def test_history_is_injected_after_the_first_iteration(monkeypatch):
    """At iteration 1 the model must still see the prior conversation turns."""
    llm = _RecordingLLM()
    node = _node_with(llm, monkeypatch)

    await node(_mid_loop_state(), {"configurable": {"__access_token": "tok"}}, _runtime())

    contents = [m.content for m in llm.seen if isinstance(m.content, str)]
    assert "my pension contributions look wrong on my payslip" in contents, (
        "prior user turns dropped at iteration>0 — the model loses the context "
        f"that justified its own in-flight tool call. Saw: {contents!r}"
    )
    assert "Employer contributions are set at your elected percentage." in contents

    assert isinstance(llm.seen[0], SystemMessage)
    assert "## Conversation History" in llm.seen[0].content


@pytest.mark.asyncio
async def test_history_precedes_question_and_keeps_tool_pair_adjacent(monkeypatch):
    """Ordering invariant: [system, history..., question, tool_call, tool_result].

    History must go BEFORE the current HumanMessage so the trailing
    tool_use/tool_result pair stays adjacent — Bedrock/Anthropic reject a
    tool_use that is not immediately followed by its tool_result.
    """
    llm = _RecordingLLM()
    node = _node_with(llm, monkeypatch)

    await node(_mid_loop_state(), {"configurable": {"__access_token": "tok"}}, _runtime())

    assert isinstance(llm.seen[-1], ToolMessage)
    tool_call_msg = llm.seen[-2]
    assert isinstance(tool_call_msg, AIMessage) and tool_call_msg.tool_calls

    question_idx = next(i for i, m in enumerate(llm.seen) if m.content == "open the case")
    history_idx = next(
        i for i, m in enumerate(llm.seen)
        if m.content == "my pension contributions look wrong on my payslip"
    )
    assert history_idx < question_idx < len(llm.seen) - 2


@pytest.mark.asyncio
async def test_history_carries_no_retrieval_payload(monkeypatch):
    """BTGAI-2306: replay the turns, not the Kendra results attached to them.

    ``response_metadata`` (sources / source_docs / status_trail) and tool_calls
    are dropped — a prior answer re-enters the window as plain text only.
    """
    llm = _RecordingLLM()
    node = _node_with(llm, monkeypatch)

    await node(_mid_loop_state(), {"configurable": {"__access_token": "tok"}}, _runtime())

    replayed = next(
        m for m in llm.seen
        if m.content == "Employer contributions are set at your elected percentage."
    )
    assert not (replayed.response_metadata or {}), (
        f"retrieval payload replayed into the skill window: {replayed.response_metadata!r}"
    )
    assert not getattr(replayed, "tool_calls", None)
    assert not (replayed.additional_kwargs or {})


@pytest.mark.asyncio
async def test_current_question_is_not_duplicated_by_history(monkeypatch):
    """A prior turn whose text equals the current question is skipped.

    ``outer_messages[:-1]`` normally excludes the live question, but on resume
    paths the thread can end with an AIMessage — in which case the question
    lands inside the history slice and would be sent twice.

    model_node builds its own current turn, so it keeps BOTH the slice and
    ``exclude_text``. Only the reasoner drops them, because only the reasoner
    substitutes the request into the transcript instead of appending it.
    """
    llm = _RecordingLLM()
    node = _node_with(llm, monkeypatch)

    state = _mid_loop_state(messages=[
        HumanMessage(content="my pension contributions look wrong on my payslip"),
        HumanMessage(content="open the case"),
        AIMessage(content="Let me get that started for you."),
    ])
    await node(state, {"configurable": {"__access_token": "tok"}}, _runtime())

    assert [m.content for m in llm.seen].count("open the case") == 1


@pytest.mark.asyncio
async def test_retrieval_executor_does_not_duplicate_the_current_question(monkeypatch):
    """The same invariant for the other ``exclude_text`` caller, which had none.

    ``_generate_rag_answer`` also appends a current turn of its own
    (``resolved_request or question``), so on a HITL-resume thread ending in an
    AIMessage its ``[:-1]`` slice leaves the live question inside history —
    exactly what ``exclude_text`` is there to catch. Untested until now, which is
    how a first pass at the reasoner fix could remove the argument and still look
    green.
    """
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode

    llm = _RecordingLLM()
    monkeypatch.setattr(
        "agent_core.graph.nodes.retrieval_executor.get_skill_llm",
        AsyncMock(return_value=llm),
    )
    for fn in ("push_thinking_step", "emit_metric"):
        monkeypatch.setattr(f"agent_core.graph.nodes.retrieval_executor.{fn}", lambda *a, **k: None)

    node = RetrievalExecutorNode.__new__(RetrievalExecutorNode)
    node._loader = None

    state = {
        "active_skill": {"skill_id": "sk-1", "skill_name": "Policy RAG"},
        "skill_messages": [SystemMessage(content="You answer policy questions.")],
        "messages": [
            HumanMessage(content="what is the expense policy?"),
            HumanMessage(content="open the case"),
            AIMessage(content="Let me get that started for you."),
        ],
        "question": "open the case",
    }

    await RetrievalExecutorNode._generate_rag_answer(
        node, state, context_text="Expenses over $50 need a receipt.",
        source_docs=[], agent_name="agent",
    )

    assert [m.content for m in llm.seen if isinstance(m.content, str)].count("open the case") == 1


_NOT_EVIDENCE = "never treat your own earlier"


def _rag_node(monkeypatch, llm):
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode

    monkeypatch.setattr(
        "agent_core.graph.nodes.retrieval_executor.get_skill_llm",
        AsyncMock(return_value=llm),
    )
    for fn in ("push_thinking_step", "emit_metric"):
        monkeypatch.setattr(f"agent_core.graph.nodes.retrieval_executor.{fn}", lambda *a, **k: None)
    node = RetrievalExecutorNode.__new__(RetrievalExecutorNode)
    node._loader = None
    return node


def _rag_state() -> dict:
    return {
        "active_skill": {"skill_id": "sk-1", "skill_name": "Policy RAG"},
        "skill_messages": [SystemMessage(content="You answer policy questions.")],
        "messages": [
            HumanMessage(content="can I expense a team dinner?"),
            AIMessage(content="Yes, team dinners are reimbursable."),
            HumanMessage(content="and if the charge was reversed?"),
        ],
        "question": "and if the charge was reversed?",
    }


@pytest.mark.asyncio
async def test_model_node_history_clause_excludes_own_answers_as_evidence(monkeypatch):
    llm = _RecordingLLM()
    node = _node_with(llm, monkeypatch)

    await node(_mid_loop_state(), {"configurable": {"__access_token": "tok"}}, _runtime())

    assert _NOT_EVIDENCE in llm.seen[0].content


@pytest.mark.asyncio
async def test_rag_answer_with_context_and_history_excludes_own_answers_as_evidence(monkeypatch):
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode

    llm = _RecordingLLM()
    node = _rag_node(monkeypatch, llm)

    await RetrievalExecutorNode._generate_rag_answer(
        node, _rag_state(), context_text="Receipts are required over $75.",
        source_docs=[], agent_name="agent",
    )

    system = next(m for m in llm.seen if isinstance(m, SystemMessage))
    assert "PRE-FETCHED CONTEXT" in system.content
    assert _NOT_EVIDENCE in system.content


@pytest.mark.asyncio
async def test_rag_answer_without_context_but_with_history_excludes_own_answers_as_evidence(monkeypatch):
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode

    llm = _RecordingLLM()
    node = _rag_node(monkeypatch, llm)

    await RetrievalExecutorNode._generate_rag_answer(
        node, _rag_state(), context_text="", source_docs=[], agent_name="agent",
    )

    system = next(m for m in llm.seen if isinstance(m, SystemMessage))
    assert "No documents were retrieved" in system.content
    assert _NOT_EVIDENCE in system.content
