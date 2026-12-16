"""Tests for ``conversation_history`` — the shared outer-thread replay helper —
and for the Reasoner prompt assembly built on top of it.

Every node that replays the thread to an LLM (reasoner, retrieval_executor,
model_node) used to carry its own copy of

    [m for m in state["messages"][:-1] if isinstance(m, (HumanMessage, AIMessage))]

which passed the raw message objects through. That meant each turn's
``response_metadata`` (``sources`` / ``source_docs`` / ``status_trail``, stamped
on by postprocess) rode along into the next turn's window (BTGAI-2306). These
tests pin the single helper all three now share.

The second half covers Reasoner message ORDER. The Reasoner used to rebuild its
prompt from two sources — the transcript, and ``question`` — assuming
``messages[-1]`` was always the current request. An in-skill ``ask_user`` breaks
that: ``HumanInputNode`` appends the Q&A, so the last message is the user's form
answer. Slicing it off with ``[:-1]``, filtering the request out by text, and
appending the request at the end reversed the turn — the details the user had
just submitted were dropped or read as if they preceded the request they
answered, so the agent asked again for what it had already been told.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph.message import add_messages

from agent_core.utils.text import conversation_history


def test_keeps_human_and_ai_turns_in_order():
    out = conversation_history([
        HumanMessage(content="how much PTO do I get?"),
        AIMessage(content="20 days per year."),
        HumanMessage(content="what about India?"),
    ])

    assert [type(m) for m in out] == [HumanMessage, AIMessage, HumanMessage]
    assert [m.content for m in out] == [
        "how much PTO do I get?", "20 days per year.", "what about India?",
    ]


def test_drops_retrieval_payload_from_response_metadata():
    """The whole point: replay the turn, not the Kendra results attached to it."""
    out = conversation_history([
        AIMessage(
            content="Employer match is 5%.",
            response_metadata={
                "sources": [{"title": "Pension Policy", "uri": "https://kb/pension"}],
                "source_docs": [{"excerpt": "Employer match is 5% of base pay..."}],
                "status_trail": [{"step": "searching knowledge base"}],
            },
            additional_kwargs={"foo": "bar"},
        ),
    ])

    assert len(out) == 1
    assert out[0].content == "Employer match is 5%."
    assert not (out[0].response_metadata or {})
    assert not (out[0].additional_kwargs or {})


def test_drops_tool_calls():
    """A replayed tool_use with no matching tool_result is rejected by Bedrock."""
    out = conversation_history([
        AIMessage(
            content="Filing that now.",
            tool_calls=[{"name": "submit_hr_case", "args": {}, "id": "tc-1"}],
        ),
    ])

    assert out[0].content == "Filing that now."
    assert not out[0].tool_calls


def test_skips_non_conversational_and_empty_turns():
    """System/Tool messages and empty content never reach the window.

    Bedrock rejects empty content blocks, so a tool-call-only AIMessage (which
    normalizes to "") must be dropped rather than replayed as a blank turn.
    """
    out = conversation_history([
        SystemMessage(content="you are a helpful assistant"),
        ToolMessage(content='{"status":"ok"}', tool_call_id="tc-1"),
        AIMessage(content="", tool_calls=[{"name": "get_leave_balance", "args": {}, "id": "tc-1"}]),
        HumanMessage(content="still here"),
    ])

    assert [m.content for m in out] == ["still here"]


def test_flattens_list_content_blocks():
    out = conversation_history([
        AIMessage(content=[
            {"type": "text", "text": "Employer match"},
            {"type": "text", "text": "is 5%."},
        ]),
    ])

    assert out[0].content == "Employer match is 5%."


def test_exclude_text_drops_the_current_question():
    """Guards the resume path, where [:-1] does not exclude the live question.

    Still load-bearing for model_node and retrieval_executor: both append a
    current turn of their own, so both need it filtered out of history. The
    Reasoner no longer passes it — it substitutes in place instead.
    """
    out = conversation_history(
        [
            HumanMessage(content="my pension looks wrong"),
            HumanMessage(content="open the case"),
            AIMessage(content="Let me get that started."),
        ],
        exclude_text="open the case",
    )

    assert [m.content for m in out] == [
        "my pension looks wrong", "Let me get that started.",
    ]


def test_handles_none_and_empty_input():
    assert conversation_history(None) == []
    assert conversation_history([]) == []


# ══════════════════════════════════════════════════════════════════════════
# Reasoner prompt assembly — message ORDER
# ══════════════════════════════════════════════════════════════════════════


def _reasoner_prompt(state: dict) -> list:
    """Build the Reasoner prompt the way ``ReasonerThinkNode`` does.

    Mirrors the node's own two lines so the test pins the wiring (unsliced
    transcript, no ``exclude_text``, ``question`` substituted at
    ``original_question``'s position), not just the builder in isolation.
    """
    from agent_core.graph.nodes.reasoner import _build_reasoning_messages

    question = state.get("resolved_request") or state["question"]
    return _build_reasoning_messages(
        question=question,
        reasoning_steps=state.get("reasoning_steps") or [],
        summary_text=(state.get("summary") or {}).get("summary", ""),
        history=conversation_history(state.get("messages") or []),
        original_question=state.get("question") or "",
    )


def _texts(messages: list) -> list[str]:
    return [m.content for m in messages if isinstance(m.content, str)]


def test_ordinary_turn_keeps_the_request_in_place():
    """No HITL, no rewrite: the request stays where the transcript put it."""
    out = _reasoner_prompt({
        "messages": [
            HumanMessage(content="how much PTO do I get?"),
            AIMessage(content="20 days per year."),
            HumanMessage(content="what about India?"),
        ],
        "question": "what about India?",
    })

    assert _texts(out)[1:] == [
        "how much PTO do I get?", "20 days per year.", "what about India?",
    ]
    assert _texts(out).count("what about India?") == 1


def test_ask_user_answer_stays_after_the_request():
    """The regression: request → AI questions → submitted details, in that order.

    Observed non-A2A shape (ServiceNow ``create_incident``). The VPN details the
    user submitted must reach the model, and must come BEFORE the generated
    tool-call/result pair — not after the AI question that solicited them.
    """
    request = "Are meals reimbursable? Also open an IT ticket."
    details = "VPN; cannot connect; troubleshooting attempted; work blocked"
    out = _reasoner_prompt({
        "messages": [
            HumanMessage(content=request),
            AIMessage(content="Which application? What error? What troubleshooting?"),
            HumanMessage(content=details),
        ],
        "question": request,
        "reasoning_steps": [
            {"step_id": "rs_1", "skill": "Kota", "result": "INC0012345 created",
             "input": {"query": "open VPN incident"}},
        ],
    })

    texts = _texts(out)
    assert texts[1:4] == [
        request,
        "Which application? What error? What troubleshooting?",
        details,
    ]
    assert texts.index(details) < next(
        i for i, m in enumerate(out) if isinstance(m, ToolMessage)
    ), "submitted details must precede the skill result, not follow it"


def test_resolved_request_replaces_the_raw_turn_without_duplicating():
    """A follow-up like "It didn't" is rewritten in place, not appended."""
    out = _reasoner_prompt({
        "messages": [
            HumanMessage(content="try restarting the VPN client"),
            AIMessage(content="Restart it and let me know."),
            HumanMessage(content="It didn't"),
        ],
        "question": "It didn't",
        "resolved_request": "Restarting the VPN client did not fix the connection.",
    })

    texts = _texts(out)
    assert texts[1:] == [
        "try restarting the VPN client",
        "Restart it and let me know.",
        "Restarting the VPN client did not fix the connection.",
    ]
    assert "It didn't" not in texts


@pytest.mark.asyncio
async def test_setup_masks_the_persisted_message_through_the_reducer(monkeypatch):
    """SetupNode must REPLACE the current human message, not append a copy.

    Asserted through ``add_messages`` rather than on the dict SetupNode returns:
    checking the returned copy only proves a copy was emitted, and passes even if
    the reducer appends a second message — which is the whole behaviour at stake.
    """
    from agent_core.graph.nodes.setup import SetupNode

    for fn in ("emit_counter", "push_thinking_step", "reset_thinking_steps"):
        monkeypatch.setattr(f"agent_core.graph.nodes.setup.{fn}", lambda *a, **k: None)

    guardrails = AsyncMock()
    guardrails.check_input = AsyncMock(return_value=MagicMock(
        passed=True, modified_content="my SSN is <REDACTED>",
    ))
    db = MagicMock()
    db.get_agent_name = MagicMock(return_value="Test Agent")

    persisted = add_messages([], [HumanMessage(content="my SSN is 123-45-6789")])
    result = await SetupNode(guardrails=guardrails, db=db)(
        {"messages": persisted},
        {"configurable": {"thread_id": "t1"}},
        runtime=SimpleNamespace(context={"user_id": "u1", "ref_id": "r1", "user_meta": {}}),
    )

    merged = add_messages(persisted, result["messages"])
    assert len(merged) == 1, f"reducer appended instead of replacing: {_texts(merged)!r}"
    assert merged[0].content == "my SSN is <REDACTED>"
    assert merged[0].id == persisted[0].id


def test_masked_question_occupies_the_requests_position():
    """Guardrail-masked input reaches the model; the raw value never does.

    Depends on the setup rewrite above. Without it the unsliced transcript still
    holds the raw text, so dropping ``exclude_text`` would both leak the raw value
    AND duplicate the request — see the module note on why §1 ships together.
    """
    out = _reasoner_prompt({
        "messages": [
            AIMessage(content="What's the employee's id?"),
            HumanMessage(content="my SSN is <REDACTED>"),
        ],
        "question": "my SSN is <REDACTED>",
    })

    texts = _texts(out)
    assert texts[1:] == ["What's the employee's id?", "my SSN is <REDACTED>"]
    assert texts.count("my SSN is <REDACTED>") == 1
    assert not any("123-45-6789" in t for t in texts)


def test_repeated_text_replaces_the_latest_turn_and_keeps_the_thread_intact():
    """Repeated text: the scan targets the latest match, and damage stays bounded.

    Two shapes reduce to byte-identical sanitized transcripts —
    ``[Human(X), AI(...), Human(X)]`` is both "an older turn repeated X" (current
    request is the LAST match) and "an ask_user answer equal to X" (current request
    is the FIRST match). Text carries no signal that separates them, so no scan
    direction is right for both; backward is chosen because a user repeating
    themselves across turns is the common case.

    So this pins the *invariants* rather than the target: the effective request
    reaches the model exactly once, the repeated text is still present, and the
    exchange keeps its order. Only an explicit message id would target exactly —
    see the RFD's escalation note if this is ever observed in practice.
    """
    out = _reasoner_prompt({
        "messages": [
            HumanMessage(content="reset my password"),
            AIMessage(content="Which account?"),
            HumanMessage(content="reset my password"),
        ],
        "question": "reset my password",
        "resolved_request": "Reset the password on my Okta account.",
    })

    texts = _texts(out)[1:]
    assert texts.count("Reset the password on my Okta account.") == 1
    assert "reset my password" in texts, "the user's own wording must not vanish"
    assert texts.index("Which account?") == 1, "the exchange must keep its order"
    assert len(texts) == 3, f"no turn added or dropped. Saw: {texts!r}"


def test_generated_tool_calls_stay_adjacent_to_their_results():
    """ReAct invariant: every tool_use is immediately followed by its result.

    Bedrock/Anthropic reject a tool_use that isn't. Substituting inside history
    must not shift a pair apart.
    """
    out = _reasoner_prompt({
        "messages": [
            HumanMessage(content="file two tickets"),
            AIMessage(content="Which apps?"),
            HumanMessage(content="VPN and Slack"),
        ],
        "question": "file two tickets",
        "reasoning_steps": [
            {"step_id": "rs_1", "skill": "Kota", "result": "INC1", "input": {"query": "vpn"}},
            {"step_id": "rs_2", "skill": "Kota", "result": "INC2", "input": {"query": "slack"}},
        ],
    })

    for i, m in enumerate(out):
        if isinstance(m, AIMessage) and m.tool_calls:
            nxt = out[i + 1]
            assert isinstance(nxt, ToolMessage), f"tool_use at {i} not followed by a result"
            assert nxt.tool_call_id == m.tool_calls[0]["id"]


def test_clarification_resume_still_delivers_the_request_exactly_once():
    """Principle 5: presence is the floor.

    ``_handle_clarification`` overwrites ``question`` with the user's reply and
    deliberately writes NOTHING into ``messages``, so no turn matches. Without
    the fallback append the Reasoner would get no current request at all —
    strictly worse than misordering, because the request is lost rather than
    misplaced.
    """
    out = _reasoner_prompt({
        "messages": [
            HumanMessage(content="my laptop is broken"),
            AIMessage(content="Anything else I can help with?"),
        ],
        "question": "the screen flickers",
    })

    texts = _texts(out)
    assert texts.count("the screen flickers") == 1
    assert texts[-1] == "the screen flickers"


def test_summarized_turn_still_delivers_the_request_exactly_once():
    """Same fallback, other trigger: summarize compressed this turn away."""
    out = _reasoner_prompt({
        "messages": [],
        "question": "and what about the Dublin office?",
        "summary": {"summary": "User asked about PTO in several offices."},
    })

    texts = _texts(out)
    assert texts.count("and what about the Dublin office?") == 1
    assert "User asked about PTO in several offices." in out[0].content


@pytest.mark.asyncio
async def test_reasoner_node_sends_the_ask_user_answer_in_order(monkeypatch):
    """End-to-end through ``ReasonerThinkNode``, not just the builder.

    ``_reasoner_prompt`` above mirrors the node's two wiring lines, so on its own it
    would keep passing if the node started slicing or excluding again. This asserts
    on what the LLM is actually handed.
    """
    from agent_core.graph.nodes import reasoner as reasoner_mod

    seen: list = []

    class _RecordingLLM:
        def bind_tools(self, tools):
            return self

        async def astream(self, msgs, **_kwargs):
            seen.extend(msgs)
            yield AIMessage(content="here is your answer")

    monkeypatch.setattr(reasoner_mod, "get_reasoner_llm", AsyncMock(return_value=_RecordingLLM()))
    for fn in ("push_thinking_step", "emit_metric", "ensure_request_context"):
        monkeypatch.setattr(f"agent_core.graph.nodes.reasoner.{fn}", lambda *a, **k: None)

    request = "Are meals reimbursable? Also open an IT ticket."
    details = "VPN; cannot connect; troubleshooting attempted; work blocked"
    await reasoner_mod.ReasonerThinkNode()(
        {
            "question": request,
            "messages": [
                HumanMessage(content=request),
                AIMessage(content="Which application? What error?"),
                HumanMessage(content=details),
            ],
            "router_result": {"admitted_skills": [{
                "skill_id": "sk-1", "skill_name": "Kota",
                "skill_description": "IT tickets", "skill_type": "action",
            }]},
            "reasoning_steps": [],
            "pending_skill_queue": [],
        },
        SimpleNamespace(context={"user_info": "", "ref_id": "r1", "user_id": "u@x.io"}),
    )

    texts = _texts(seen)
    assert texts[1:4] == [request, "Which application? What error?", details]
    assert texts.count(request) == 1


def test_builder_does_not_mutate_its_history_argument():
    """Prompt-assembly helpers return new lists — the module's stated rule."""
    from agent_core.graph.nodes.reasoner import _build_reasoning_messages

    history = [HumanMessage(content="raw question")]
    snapshot = list(history)

    _build_reasoning_messages(
        question="resolved question",
        reasoning_steps=[],
        history=history,
        original_question="raw question",
    )

    assert history == snapshot
    assert history[0].content == "raw question"


def test_unauthorized_step_tells_the_reasoner_not_to_call_it_again():
    out = _reasoner_prompt({
        "messages": [HumanMessage(content="how much PTO do I have?")],
        "question": "how much PTO do I have?",
        "reasoning_steps": [
            {
                "step_id": "rs_1",
                "skill": "Workday Agent",
                "result": "It seems your query requires workday and it's not connected.",
                "status": "unauthorized",
            },
        ],
    })

    result = next(m for m in out if isinstance(m, ToolMessage)).content
    assert result.startswith("[SKILL NOT AUTHORIZED]")
    assert "Do NOT call it again" in result
    assert result.endswith("It seems your query requires workday and it's not connected.")
