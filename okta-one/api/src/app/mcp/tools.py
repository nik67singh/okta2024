"""MCP tools that expose Dex.

One conversational tool, ``ask_dex``, so the host does not do the routing: the
question goes into Dex's graph the same way the web UI sends it, and skill
routing, guardrails and PII masking stay inside Dex.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.types import CallToolResult, TextContent
from observability import bind_context, emit_counter, emit_metric, get_logger

from app.mcp.caller import CallerNotReady, resolve_caller
from app.mcp.hitl import (
    DECISIONS,
    Pause,
    RefusedDecision,
    describe_pause,
    pause_structured,
    pause_text,
    resume_value,
)
from app.services.langgraph_client import LangGraphApiError, extract_interrupts, extract_source_list

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from app.api.v1.schemas import Source
    from app.mcp.caller import McpCaller
    from app.mcp.services import McpServices

logger = get_logger(__name__)

_METRIC_NAMESPACE = "OktaOne/MCP"
_TITLE_MAX_CHARS = 80
_POLL_INTERVAL_SECONDS = 1.0
_ACTIVE_RUN_STATUSES = frozenset({"pending", "running"})

ASK_DEX_DESCRIPTION = (
    "Ask Dex, Okta's internal AI assistant, about Okta: IT support, HR and people "
    "questions, finance, legal, or general company knowledge. Dex can also take "
    "actions for the user, such as raising a ServiceNow ticket, after the user "
    "approves them. Send the user's question in their own words. To continue a "
    "conversation, pass the thread_id from the previous answer. When Dex needs input, "
    "use dex_respond."
)

ASK_DEX_STATUS_DESCRIPTION = (
    "Get the latest result of a Dex conversation. Use it when ask_dex said Dex is "
    "still working, with the thread_id it returned. It waits for the answer for a "
    "short time, so you can call it again at once."
)

DEX_RESPOND_DESCRIPTION = (
    "Reply to Dex when it is waiting for input (status needs_input). Use decision "
    '"answer" to send the user\'s answer to a question, "cancel" to stop a request, '
    'or "feedback" to ask for a change to a prepared action. Only the user can submit '
    "an action, in the Dex web app; this tool cannot approve or submit anything. "
    "Send only what the user actually said."
)


def _text_result(
    text: str, *, is_error: bool = False, structured: dict[str, Any] | None = None
) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structured_content=structured,
        is_error=is_error,
    )


def extract_answer(final: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """Return the last assistant message text from a run's final state, and that message.

    The message carries the answer's sources, so both must come from the same turn.
    """
    messages = final.get("messages")
    if isinstance(messages, list):
        for msg in reversed(messages):
            if not isinstance(msg, dict):
                continue
            if msg.get("type") not in ("ai", "assistant") and msg.get("role") not in (
                "ai",
                "assistant",
            ):
                continue
            content = msg.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip(), msg
            if isinstance(content, list):
                joined = "".join(
                    str(block.get("text", ""))
                    for block in content
                    if isinstance(block, dict) and block.get("type") == "text"
                ).strip()
                if joined:
                    return joined, msg
    return "", None


def _source_lines(sources: list[Source]) -> str:
    """A numbered list of the answer's sources, in markdown.

    Source URIs come from retrieved content, so only an http(s) URI becomes a link.
    """
    lines = []
    for index, source in enumerate(sources, start=1):
        title = (source.title or source.uri).replace("[", "(").replace("]", ")").strip()
        try:
            scheme = urlparse(source.uri).scheme.lower()
        except ValueError:
            scheme = ""
        if scheme in ("http", "https") and not any(c in source.uri for c in " <>()"):
            lines.append(f"{index}. [{title}]({source.uri})")
        else:
            lines.append(f"{index}. {title}")
    return "Sources:\n" + "\n".join(lines)


def _thread_url(services: McpServices, thread_id: str) -> str:
    return f"{services.settings.frontend_url}/thread/{thread_id}"


async def _owned_thread(services: McpServices, caller: McpCaller, thread_id: str) -> bool:
    """True when ``thread_id`` exists and belongs to the caller.

    LangGraph does not isolate threads per user, so ownership is checked here
    against the ``user_sub`` stamped at creation, as the web api does.
    """
    try:
        thread = await services.langgraph.get_thread(thread_id, caller.access_token)
    except LangGraphApiError:
        return False
    owner = (thread.get("metadata") or {}).get("user_sub", "")
    return bool(owner) and owner == caller.user_sub


async def _create_thread(services: McpServices, caller: McpCaller, question: str) -> str:
    title = " ".join(question.split())[:_TITLE_MAX_CHARS] or "New conversation"
    thread = await services.langgraph.create_thread(
        caller.access_token,
        metadata={
            "user_sub": caller.user_sub,
            "channel": "mcp",
            "client": "okta-one-mcp",
            "title": title,
            "title_status": "ready",
        },
    )
    return str(thread.get("thread_id", ""))


async def _wait_for_run(
    services: McpServices, caller: McpCaller, thread_id: str, run_id: str, budget: float
) -> str:
    """Poll the run until it leaves pending/running or the budget ends.

    Returns the last status seen. Polling (not a held connection) keeps the run
    independent of this request: it continues on the queue workers either way.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + budget
    status = "pending"
    while True:
        run = await services.langgraph.get_run(thread_id, run_id, caller.access_token)
        status = str(run.get("status", ""))
        if status not in _ACTIVE_RUN_STATUSES:
            return status
        remaining = deadline - loop.time()
        if remaining <= 0:
            return status
        await asyncio.sleep(min(_POLL_INTERVAL_SECONDS, remaining))


async def thread_result(
    services: McpServices, caller: McpCaller, thread_id: str, *, run_status: str
) -> CallToolResult:
    """Map the thread's latest state to a tool result."""
    url = _thread_url(services, thread_id)
    if run_status in _ACTIVE_RUN_STATUSES:
        return _text_result(
            f"Dex is still working on this. Call ask_dex_status with thread_id {thread_id} "
            f"in a moment for the answer. It will also appear at {url}.",
            structured={"thread_id": thread_id, "status": "running"},
        )
    if run_status not in ("success", "interrupted"):
        logger.warning("Dex run ended without an answer", run_status=run_status)
        return _text_result(
            "Dex could not finish this request. Try again shortly.",
            is_error=True,
            structured={"thread_id": thread_id, "status": "error"},
        )

    state = await services.langgraph.get_thread_state(thread_id, caller.access_token)
    interrupts = extract_interrupts(state)
    if interrupts:
        return _pause_result(describe_pause(interrupts[0]), thread_id=thread_id, url=url)

    values = state.get("values") if isinstance(state, dict) else None
    answer, message = extract_answer(values if isinstance(values, dict) else {})
    answer = answer or "Dex finished but returned no answer."
    sources = extract_source_list(message) or []
    text = f"{answer}\n\n{_source_lines(sources)}" if sources else answer
    structured: dict[str, Any] = {"thread_id": thread_id, "status": "answered", "answer": answer}
    if sources:
        structured["sources"] = [{"title": s.title, "uri": s.uri} for s in sources]
    return _text_result(f"{text}\n\n(thread_id: {thread_id})", structured=structured)


def _pause_result(pause: Pause, *, thread_id: str, url: str) -> CallToolResult:
    return _text_result(
        pause_text(pause, thread_id=thread_id, web_url=url),
        structured=pause_structured(pause, thread_id=thread_id, web_url=url),
    )


async def _current_pause(services: McpServices, caller: McpCaller, thread_id: str) -> Pause | None:
    state = await services.langgraph.get_thread_state(thread_id, caller.access_token)
    interrupts = extract_interrupts(state)
    return describe_pause(interrupts[0]) if interrupts else None


async def _start_and_wait(
    services: McpServices,
    caller: McpCaller,
    thread_id: str,
    *,
    tool: str,
    user_message: str | None = None,
    resume_value: dict[str, Any] | None = None,
) -> CallToolResult:
    """Start a background run and wait for it within the inline budget."""
    run = await services.langgraph.create_background_run(
        thread_id,
        user_message=user_message,
        resume_value=resume_value,
        context=caller.context,
        access_token=caller.access_token,
        run_kind="fresh" if user_message is not None else "resume",
    )
    run_id = str(run.get("run_id", ""))
    status = await _wait_for_run(
        services, caller, thread_id, run_id, services.settings.mcp_inline_budget_seconds
    )
    if status in _ACTIVE_RUN_STATUSES:
        emit_counter("RunHandoff", dimensions={"tool": tool}, namespace=_METRIC_NAMESPACE)
    return await thread_result(services, caller, thread_id, run_status=status)


async def _run_turn(
    services: McpServices, caller: McpCaller, thread_id: str, question: str
) -> CallToolResult:
    """Run one ``ask_dex`` turn.

    On a paused question, the message is the answer. On a paused approval, the
    message is not sent: free text such as "yes" would approve the action.
    """
    pause = await _current_pause(services, caller, thread_id)
    if pause is not None and pause.kind == "approval":
        return _pause_result(pause, thread_id=thread_id, url=_thread_url(services, thread_id))
    if pause is not None:
        value = resume_value(pause, decision="answer", answer=question, form_values=None)
        return await _start_and_wait(
            services, caller, thread_id, tool="ask_dex", resume_value=value
        )
    return await _start_and_wait(services, caller, thread_id, tool="ask_dex", user_message=question)


async def ask_dex(services: McpServices, question: str, thread_id: str = "") -> CallToolResult:
    """Handle the ``ask_dex`` tool for the authenticated caller."""
    if not question.strip():
        return _text_result("Ask Dex a question.", is_error=True)
    return await _with_caller(
        services, "ask_dex", lambda caller: _ask(services, caller, question, thread_id)
    )


async def ask_dex_status(services: McpServices, thread_id: str) -> CallToolResult:
    """Handle the ``ask_dex_status`` tool: the latest result on a thread."""
    return await _with_caller(
        services, "ask_dex_status", lambda caller: _status(services, caller, thread_id)
    )


async def _with_caller(
    services: McpServices,
    tool: str,
    handler: Callable[[McpCaller], Awaitable[CallToolResult]],
) -> CallToolResult:
    """Resolve the authenticated caller, run ``handler`` and record the outcome."""
    token = get_access_token()
    if token is None or not token.subject:
        # The SDK refuses unauthenticated requests before tools run.
        logger.error("MCP tool ran without a verified caller", mcp_tool=tool)
        return _text_result("Request could not be authenticated.", is_error=True)

    bind_context(user_sub=token.subject[:8], mcp_client_id=token.client_id, mcp_tool=tool)
    loop = asyncio.get_running_loop()
    started = loop.time()
    status = "ok"
    try:
        caller = await resolve_caller(services, token)
        result = await handler(caller)
        if result.is_error:
            status = "refused"
    except CallerNotReady as exc:
        status = "not_ready"
        result = _text_result(exc.user_message, is_error=True)
    except LangGraphApiError as exc:
        status = "error"
        logger.error("MCP tool LangGraph call failed", status=exc.status, detail=exc.detail[:200])
        result = _text_result("Dex could not answer right now. Try again shortly.", is_error=True)

    emit_counter(
        "ToolCall", dimensions={"tool": tool, "status": status}, namespace=_METRIC_NAMESPACE
    )
    emit_metric(
        "ToolLatency",
        (loop.time() - started) * 1000,
        unit="Milliseconds",
        dimensions={"tool": tool},
        namespace=_METRIC_NAMESPACE,
    )
    return result


async def _ask(
    services: McpServices, caller: McpCaller, question: str, thread_id: str
) -> CallToolResult:
    if thread_id and not await _owned_thread(services, caller, thread_id):
        logger.warning("MCP caller asked about a thread it does not own", thread_id=thread_id[:8])
        return _text_result("That conversation was not found.", is_error=True)
    if not thread_id:
        thread_id = await _create_thread(services, caller, question)
    bind_context(thread_id=thread_id)

    # Held only while the run starts, so a web resume cannot race the start.
    # A run already in progress is refused by LangGraph (multitask "reject").
    lock_token = services.hitl_thread_lock.try_lock(thread_id)
    if lock_token is None:
        return _busy_result(thread_id)
    try:
        return await _run_turn(services, caller, thread_id, question)
    except LangGraphApiError as exc:
        if exc.status == 409:
            return _busy_result(thread_id)
        raise
    finally:
        services.hitl_thread_lock.unlock(thread_id, lock_token)


async def dex_respond(
    services: McpServices,
    thread_id: str,
    decision: str,
    answer: str = "",
    form_values: dict[str, Any] | None = None,
    tool_call_id: str = "",
) -> CallToolResult:
    """Handle the ``dex_respond`` tool: answer or cancel a paused Dex request."""
    return await _with_caller(
        services,
        "dex_respond",
        lambda caller: _respond(
            services, caller, thread_id, decision.strip().lower(), answer, form_values, tool_call_id
        ),
    )


async def _respond(
    services: McpServices,
    caller: McpCaller,
    thread_id: str,
    decision: str,
    answer: str,
    form_values: dict[str, Any] | None,
    tool_call_id: str,
) -> CallToolResult:
    if not thread_id or not await _owned_thread(services, caller, thread_id):
        return _text_result("That conversation was not found.", is_error=True)
    bind_context(thread_id=thread_id)
    if decision not in DECISIONS:
        return _text_result(
            f"Unknown decision {decision!r}. Use one of: {', '.join(DECISIONS)}.", is_error=True
        )

    lock_token = services.hitl_thread_lock.try_lock(thread_id)
    if lock_token is None:
        return _busy_result(thread_id)
    try:
        pause = await _current_pause(services, caller, thread_id)
        if pause is None:
            return _text_result(
                "Dex is not waiting for input in this conversation. "
                f"Call ask_dex_status with thread_id {thread_id} for the latest result.",
                is_error=True,
            )
        if tool_call_id and pause.tool_call_id and tool_call_id != pause.tool_call_id:
            return _pause_result(pause, thread_id=thread_id, url=_thread_url(services, thread_id))
        try:
            value = resume_value(pause, decision=decision, answer=answer, form_values=form_values)
        except RefusedDecision as exc:
            logger.info("MCP HITL decision refused", decision=decision, input_type=pause.kind)
            return _text_result(
                f"{exc.reason}\n\n"
                + pause_text(pause, thread_id=thread_id, web_url=_thread_url(services, thread_id)),
                is_error=True,
            )
        logger.info("MCP HITL decision", decision=decision, input_type=pause.kind)
        emit_counter(
            "HitlDecision",
            dimensions={"decision": decision, "surface": "mcp"},
            namespace=_METRIC_NAMESPACE,
        )
        return await _start_and_wait(
            services, caller, thread_id, tool="dex_respond", resume_value=value
        )
    except LangGraphApiError as exc:
        if exc.status == 409:
            return _busy_result(thread_id)
        raise
    finally:
        services.hitl_thread_lock.unlock(thread_id, lock_token)


async def _status(services: McpServices, caller: McpCaller, thread_id: str) -> CallToolResult:
    if not thread_id or not await _owned_thread(services, caller, thread_id):
        return _text_result("That conversation was not found.", is_error=True)
    bind_context(thread_id=thread_id)
    runs = await services.langgraph.list_runs(thread_id, caller.access_token, limit=1)
    run_status = str(runs[0].get("status", "")) if runs else "success"
    run_id = str(runs[0].get("run_id", "")) if runs else ""
    if run_status in _ACTIVE_RUN_STATUSES and run_id:
        # Wait here: hosts often call this again at once, then give up.
        run_status = await _wait_for_run(
            services, caller, thread_id, run_id, services.settings.mcp_inline_budget_seconds
        )
    return await thread_result(services, caller, thread_id, run_status=run_status)


def _busy_result(thread_id: str) -> CallToolResult:
    return _text_result(
        "Dex is still working on the last message in this conversation. "
        f"Call ask_dex_status with thread_id {thread_id} for the result.",
        structured={"thread_id": thread_id, "status": "running"},
    )
