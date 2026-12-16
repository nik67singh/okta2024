"""Unit tests for the Dex MCP tools (ask_dex, ask_dex_status)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis
import pytest
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken

from app.mcp import tools
from app.mcp.caller import CallerNotReady, McpCaller
from app.services.hitl_thread_lock import HitlThreadLock
from app.services.langgraph_client import LangGraphApiError

if TYPE_CHECKING:
    from collections.abc import Iterator

UID = "00uTESTUSER"
THREAD = "11111111-1111-1111-1111-111111111111"
RUN = "22222222-2222-2222-2222-222222222222"
CALLER = McpCaller(user_sub=UID, access_token="okta-at", context={"user_id": UID})

QUESTION_STATE = {
    "values": {"messages": []},
    "tasks": [
        {
            "interrupts": [
                {
                    "value": {
                        "type": "ask_user",
                        "tool_call_id": "call-q",
                        "question": "Which department?",
                        "form": {
                            "fields": [
                                {
                                    "id": "dept",
                                    "label": "Department",
                                    "component_type": "select",
                                    "required": True,
                                    "options": [
                                        {"label": "Engineering", "value": "eng"},
                                        {"label": "People", "value": "hr"},
                                    ],
                                },
                                {"id": "note", "component_type": "markdown", "value": "x"},
                            ]
                        },
                    }
                }
            ]
        }
    ],
}
APPROVAL_WITH_FEEDBACK = {
    "values": {"messages": []},
    "tasks": [
        {
            "interrupts": [
                {
                    "value": {
                        "type": "tool_approval",
                        "tool_call_id": "call-a",
                        "decisions": ["approve", "reject", "respond"],
                        "tool_args": {"user_message": "Create an IT case?"},
                    }
                }
            ]
        }
    ],
}
ANSWERED_STATE = {
    "values": {
        "messages": [{"type": "human", "content": "q"}, {"type": "ai", "content": "The VPN guide."}]
    },
    "tasks": [],
}
PAUSED_STATE = {
    "values": {"messages": []},
    "tasks": [
        {
            "interrupts": [
                {
                    "value": {
                        "type": "tool_approval",
                        "tool_args": {"user_message": "Create an IT case?"},
                    }
                }
            ]
        }
    ],
}


def _services(**langgraph: Any) -> MagicMock:
    services = MagicMock()
    services.settings.frontend_url = "http://localhost:3000"
    services.settings.mcp_inline_budget_seconds = 5
    services.hitl_thread_lock = HitlThreadLock(fakeredis.FakeRedis(decode_responses=True))
    lg = MagicMock()
    lg.get_thread = AsyncMock(return_value={"metadata": {"user_sub": UID}})
    lg.create_thread = AsyncMock(return_value={"thread_id": THREAD})
    lg.get_thread_state = AsyncMock(side_effect=[{"tasks": []}, ANSWERED_STATE])
    lg.create_background_run = AsyncMock(return_value={"run_id": RUN})
    lg.get_run = AsyncMock(return_value={"status": "success"})
    lg.list_runs = AsyncMock(return_value=[{"status": "success"}])
    for name, value in langgraph.items():
        setattr(lg, name, value)
    services.langgraph = lg
    return services


@pytest.fixture()
def authenticated() -> Iterator[None]:
    token = AccessToken(token="t", client_id="0oaTEST", scopes=["dex:ask"], subject=UID)
    reset = auth_context_var.set(AuthenticatedUser(token))
    try:
        yield
    finally:
        auth_context_var.reset(reset)


@pytest.fixture()
def caller_ready() -> Iterator[AsyncMock]:
    with patch("app.mcp.tools.resolve_caller", AsyncMock(return_value=CALLER)) as resolve:
        yield resolve


@pytest.fixture(autouse=True)
def _fast_polling() -> Iterator[None]:
    with patch("app.mcp.tools._POLL_INTERVAL_SECONDS", 0.01):
        yield


async def test_no_verified_token_is_refused() -> None:
    result = await tools.ask_dex(_services(), "hello")

    assert result.is_error
    assert "authenticated" in result.content[0].text


@pytest.mark.usefixtures("authenticated")
async def test_caller_without_dex_record_gets_sign_in_message() -> None:
    services = _services()
    with patch(
        "app.mcp.tools.resolve_caller", AsyncMock(side_effect=CallerNotReady("Sign in to Dex once"))
    ):
        result = await tools.ask_dex(services, "hello")

    assert result.is_error
    assert result.content[0].text == "Sign in to Dex once"
    services.langgraph.create_thread.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_new_question_creates_owned_thread_and_returns_answer() -> None:
    services = _services()

    result = await tools.ask_dex(services, "How do I set up the VPN?")

    assert not result.is_error
    assert "The VPN guide." in result.content[0].text
    assert result.structured_content == {
        "thread_id": THREAD,
        "status": "answered",
        "answer": "The VPN guide.",
    }
    metadata = services.langgraph.create_thread.call_args.kwargs["metadata"]
    assert metadata["user_sub"] == UID
    assert metadata["client"] == "okta-one-mcp"
    run_kwargs = services.langgraph.create_background_run.call_args.kwargs
    assert run_kwargs["user_message"] == "How do I set up the VPN?"
    assert run_kwargs["access_token"] == "okta-at"


def _answered_with_sources(sources: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "values": {
            "messages": [
                {"type": "human", "content": "q"},
                {
                    "type": "ai",
                    "content": "The WFH limit is $500.",
                    "response_metadata": {"sources": sources},
                },
            ]
        },
        "tasks": [],
    }


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_answer_lists_its_sources() -> None:
    services = _services(get_thread_state=AsyncMock(side_effect=[{"tasks": []}, _answered_with_sources([
        {"uri": "https://okta.example.com/wfh", "title": "WFH [New Joinee] Policy"},
        {"uri": "https://okta.example.com/expenses", "title": ""},
    ])]))

    result = await tools.ask_dex(services, "What is my WFH limit?")

    text = result.content[0].text
    assert "Sources:\n1. [WFH (New Joinee) Policy](https://okta.example.com/wfh)" in text
    assert "2. [https://okta.example.com/expenses](https://okta.example.com/expenses)" in text
    assert text.index("Sources:") < text.index("(thread_id:")
    assert result.structured_content["answer"] == "The WFH limit is $500."
    assert result.structured_content["sources"] == [
        {"title": "WFH [New Joinee] Policy", "uri": "https://okta.example.com/wfh"},
        {"title": "", "uri": "https://okta.example.com/expenses"},
    ]


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_source_without_a_web_link_is_plain_text() -> None:
    services = _services(get_thread_state=AsyncMock(side_effect=[{"tasks": []}, _answered_with_sources([
        {"uri": "javascript:alert(1)", "title": "Bad link"},
        {"uri": "s3://bucket/doc.pdf", "title": "Internal doc"},
        {"uri": "https://[broken", "title": "Malformed link"},
    ])]))

    result = await tools.ask_dex(services, "What is my WFH limit?")

    text = result.content[0].text
    assert "1. Bad link" in text
    assert "2. Internal doc" in text
    assert "3. Malformed link" in text
    assert "](" not in text
    assert not result.is_error
    assert result.structured_content["status"] == "answered"


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_answer_without_sources_has_no_sources_section() -> None:
    result = await tools.ask_dex(_services(), "How do I set up the VPN?")

    assert "Sources:" not in result.content[0].text
    assert "sources" not in result.structured_content


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_thread_owned_by_another_user_is_refused() -> None:
    services = _services(get_thread=AsyncMock(return_value={"metadata": {"user_sub": "00uOTHER"}}))

    result = await tools.ask_dex(services, "hello", THREAD)

    assert result.is_error
    services.langgraph.create_background_run.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_thread_without_owner_metadata_is_refused() -> None:
    services = _services(get_thread=AsyncMock(return_value={"metadata": {}}))

    result = await tools.ask_dex(services, "hello", THREAD)

    assert result.is_error
    services.langgraph.create_background_run.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_paused_question_is_resumed_with_the_message() -> None:
    services = _services(get_thread_state=AsyncMock(side_effect=[QUESTION_STATE, ANSWERED_STATE]))

    await tools.ask_dex(services, "Engineering", THREAD)

    run_kwargs = services.langgraph.create_background_run.call_args.kwargs
    assert run_kwargs["resume_value"] == {"message": "Engineering", "tool_call_id": "call-q"}
    assert run_kwargs["user_message"] is None


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_ask_dex_never_resumes_a_paused_approval() -> None:
    # "yes" is classified as approve by the agent, so it must not reach the run.
    services = _services(get_thread_state=AsyncMock(return_value=PAUSED_STATE))

    result = await tools.ask_dex(services, "yes", THREAD)

    services.langgraph.create_background_run.assert_not_called()
    assert result.structured_content["status"] == "needs_input"
    assert result.structured_content["submitted"] is False


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_run_that_pauses_for_approval_returns_needs_input() -> None:
    services = _services(
        get_run=AsyncMock(return_value={"status": "interrupted"}),
        get_thread_state=AsyncMock(side_effect=[{"tasks": []}, PAUSED_STATE]),
    )

    result = await tools.ask_dex(services, "Raise an IT case")

    data = result.structured_content
    assert data["status"] == "needs_input"
    assert data["input_type"] == "approval"
    assert data["submitted"] is False
    assert data["host_actions"] == ["cancel"]
    text = result.content[0].text
    assert "Create an IT case?" in text
    assert "NOTHING HAS BEEN SUBMITTED YET" in text
    assert f"/thread/{THREAD}" in text


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_paused_question_lists_its_fields() -> None:
    services = _services(
        get_run=AsyncMock(return_value={"status": "interrupted"}),
        get_thread_state=AsyncMock(side_effect=[{"tasks": []}, QUESTION_STATE]),
    )

    result = await tools.ask_dex(services, "Raise an HR case")

    data = result.structured_content
    assert data["input_type"] == "question"
    assert data["host_actions"] == ["answer", "cancel"]
    assert data["tool_call_id"] == "call-q"
    assert data["fields"][0]["id"] == "dept"
    assert data["fields"][0]["options"] == [
        {"value": "eng", "label": "Engineering"},
        {"value": "hr", "label": "People"},
    ]
    assert '"dept"' in result.content[0].text


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_run_longer_than_budget_hands_off() -> None:
    services = _services(get_run=AsyncMock(return_value={"status": "running"}))
    services.settings.mcp_inline_budget_seconds = 0.05

    result = await tools.ask_dex(services, "slow question")

    assert not result.is_error
    assert result.structured_content == {"thread_id": THREAD, "status": "running"}
    assert "ask_dex_status" in result.content[0].text


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_failed_run_is_an_error() -> None:
    services = _services(get_run=AsyncMock(return_value={"status": "error"}))

    result = await tools.ask_dex(services, "hello")

    assert result.is_error
    assert result.structured_content == {"thread_id": THREAD, "status": "error"}


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_busy_thread_lock_returns_running_without_starting_a_run() -> None:
    services = _services()
    services.hitl_thread_lock.try_lock(THREAD)

    result = await tools.ask_dex(services, "hello", THREAD)

    assert result.structured_content == {"thread_id": THREAD, "status": "running"}
    services.langgraph.create_background_run.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_langgraph_conflict_returns_running() -> None:
    services = _services(
        create_background_run=AsyncMock(side_effect=LangGraphApiError(409, "busy"))
    )

    result = await tools.ask_dex(services, "hello", THREAD)

    assert result.structured_content == {"thread_id": THREAD, "status": "running"}


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_lock_is_released_after_the_turn() -> None:
    services = _services()

    await tools.ask_dex(services, "hello", THREAD)

    assert services.hitl_thread_lock.try_lock(THREAD) is not None


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_langgraph_failure_is_a_safe_error() -> None:
    services = _services(create_thread=AsyncMock(side_effect=LangGraphApiError(502, "upstream")))

    result = await tools.ask_dex(services, "hello")

    assert result.is_error
    assert "upstream" not in result.content[0].text


@pytest.mark.usefixtures("authenticated")
async def test_blank_question_is_refused_before_auth_work() -> None:
    with patch("app.mcp.tools.resolve_caller", AsyncMock()) as resolve:
        result = await tools.ask_dex(_services(), "   ")

    assert result.is_error
    resolve.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_status_returns_answer_for_finished_run() -> None:
    services = _services(get_thread_state=AsyncMock(return_value=ANSWERED_STATE))

    result = await tools.ask_dex_status(services, THREAD)

    assert result.structured_content == {
        "thread_id": THREAD,
        "status": "answered",
        "answer": "The VPN guide.",
    }


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_status_reports_running_run() -> None:
    services = _services(list_runs=AsyncMock(return_value=[{"status": "running"}]))

    result = await tools.ask_dex_status(services, THREAD)

    assert result.structured_content == {"thread_id": THREAD, "status": "running"}
    services.langgraph.get_thread_state.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_status_waits_for_running_run_to_finish() -> None:
    services = _services(
        list_runs=AsyncMock(return_value=[{"run_id": RUN, "status": "running"}]),
        get_run=AsyncMock(side_effect=[{"status": "running"}, {"status": "success"}]),
        get_thread_state=AsyncMock(return_value=ANSWERED_STATE),
    )

    with patch("app.mcp.tools._POLL_INTERVAL_SECONDS", 0):
        result = await tools.ask_dex_status(services, THREAD)

    assert result.structured_content == {
        "thread_id": THREAD,
        "status": "answered",
        "answer": "The VPN guide.",
    }
    assert services.langgraph.get_run.await_count == 2


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_status_refuses_thread_owned_by_another_user() -> None:
    services = _services(get_thread=AsyncMock(return_value={"metadata": {"user_sub": "00uOTHER"}}))

    result = await tools.ask_dex_status(services, THREAD)

    assert result.is_error
    services.langgraph.get_thread_state.assert_not_called()


def test_extract_answer_reads_content_blocks() -> None:
    final = {
        "messages": [
            {
                "type": "ai",
                "content": [{"type": "text", "text": "Hi "}, {"type": "text", "text": "there"}],
            }
        ]
    }

    assert tools.extract_answer(final)[0] == "Hi there"


def _state_seq(*states: dict[str, Any]) -> AsyncMock:
    return AsyncMock(side_effect=list(states))


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_submit_is_always_refused() -> None:
    services = _services(get_thread_state=_state_seq(PAUSED_STATE))

    result = await tools.dex_respond(services, THREAD, "submit")

    assert result.is_error
    assert "Only the user can submit" in result.content[0].text
    services.langgraph.create_background_run.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_answer_to_an_approval_is_refused() -> None:
    services = _services(get_thread_state=_state_seq(PAUSED_STATE))

    result = await tools.dex_respond(services, THREAD, "answer", answer="yes")

    assert result.is_error
    services.langgraph.create_background_run.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_cancel_resumes_with_cancel() -> None:
    services = _services(get_thread_state=_state_seq(APPROVAL_WITH_FEEDBACK, ANSWERED_STATE))

    result = await tools.dex_respond(services, THREAD, "Cancel")

    assert not result.is_error
    run_kwargs = services.langgraph.create_background_run.call_args.kwargs
    assert run_kwargs["resume_value"] == {"message": "cancel", "tool_call_id": "call-a"}
    assert run_kwargs["run_kind"] == "resume"


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_feedback_uses_an_explicit_respond_decision() -> None:
    services = _services(get_thread_state=_state_seq(APPROVAL_WITH_FEEDBACK, ANSWERED_STATE))

    await tools.dex_respond(services, THREAD, "feedback", answer="ok")

    run_kwargs = services.langgraph.create_background_run.call_args.kwargs
    assert run_kwargs["resume_value"] == {
        "decision": "respond",
        "text": "ok",
        "tool_call_id": "call-a",
    }


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_feedback_is_refused_when_not_offered() -> None:
    services = _services(get_thread_state=_state_seq(PAUSED_STATE))

    result = await tools.dex_respond(services, THREAD, "feedback", answer="change the date")

    assert result.is_error
    services.langgraph.create_background_run.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_answer_sends_form_values() -> None:
    services = _services(get_thread_state=_state_seq(QUESTION_STATE, ANSWERED_STATE))

    await tools.dex_respond(services, THREAD, "answer", form_values={"dept": "eng"})

    run_kwargs = services.langgraph.create_background_run.call_args.kwargs
    assert run_kwargs["resume_value"] == {"form_values": {"dept": "eng"}, "tool_call_id": "call-q"}


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_answer_sends_free_text() -> None:
    services = _services(get_thread_state=_state_seq(QUESTION_STATE, ANSWERED_STATE))

    await tools.dex_respond(services, THREAD, "answer", answer="Engineering")

    run_kwargs = services.langgraph.create_background_run.call_args.kwargs
    assert run_kwargs["resume_value"] == {"message": "Engineering", "tool_call_id": "call-q"}


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_blank_answer_is_refused() -> None:
    services = _services(get_thread_state=_state_seq(QUESTION_STATE))

    result = await tools.dex_respond(services, THREAD, "answer", answer="  ")

    assert result.is_error
    services.langgraph.create_background_run.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_stale_tool_call_id_returns_current_pause() -> None:
    services = _services(get_thread_state=_state_seq(QUESTION_STATE))

    result = await tools.dex_respond(
        services, THREAD, "answer", answer="Engineering", tool_call_id="call-old"
    )

    services.langgraph.create_background_run.assert_not_called()
    assert result.structured_content["tool_call_id"] == "call-q"


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_when_not_paused_is_an_error() -> None:
    services = _services(get_thread_state=_state_seq({"tasks": []}))

    result = await tools.dex_respond(services, THREAD, "cancel")

    assert result.is_error
    services.langgraph.create_background_run.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_unknown_decision_is_refused() -> None:
    result = await tools.dex_respond(_services(), THREAD, "approve")

    assert result.is_error
    assert "Unknown decision" in result.content[0].text


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_refuses_thread_owned_by_another_user() -> None:
    services = _services(get_thread=AsyncMock(return_value={"metadata": {"user_sub": "00uOTHER"}}))

    result = await tools.dex_respond(services, THREAD, "cancel")

    assert result.is_error
    services.langgraph.get_thread_state.assert_not_called()


@pytest.mark.usefixtures("authenticated", "caller_ready")
async def test_respond_releases_the_thread_lock() -> None:
    services = _services(get_thread_state=_state_seq(PAUSED_STATE))

    await tools.dex_respond(services, THREAD, "submit")

    assert services.hitl_thread_lock.try_lock(THREAD) is not None
