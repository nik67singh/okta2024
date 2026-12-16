"""
Execute MCP Tool Node - Actually calls the MCP tool(s).

This node runs AFTER hitl_gate has approved the tool call(s) (either auto-approved
or human-approved via interrupt).

Responsibilities:
  1. Extract ALL tool_calls from the last AIMessage
  2. Recreate MCP tools from skill_tool_configs
  3. Execute each tool in parallel via asyncio.gather
  4. Return one ToolMessage per call with result or error

Modern LLMs (Claude 3.5+, GPT-4o) routinely emit multiple parallel tool calls
in a single AIMessage. Executing only tool_calls[0] silently drops the rest and
leaves orphaned tool_call ids in the conversation, which breaks the next LLM
turn.

Live MCP tool objects are NOT stored in state (can't be pickled). This node
recreates them per request from skill_tool_configs — NEVER cache on self:
tools carry per-user auth headers and reuse leaks tokens across users.

Injected: SkillLoader (owns MCP client for reconnects)
"""
import asyncio
import json
import uuid
from datetime import datetime, timezone
from observability import get_logger, ensure_request_context, emit_metric, emit_counter
import time
from typing import Optional

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import ToolException
from langgraph.runtime import Runtime
from agent_core.graph.state import UserContext, _CLEAR
from agent_core.services.skills.loader import SkillLoader
from agent_core.services.status import get_all_thinking_steps, push_thinking_step
from agent_core.services.human_interaction import is_topic_change
from agent_core.services.tools.ask_user import (
    ASK_USER_TOOL_NAME,
    build_ask_user_form,
    clean_questions,
    format_questions,
)
from agent_core.services.tools.a2ui import extract_a2ui_payload
from agent_core.services.tools.mcp_client import MCPNotConnectedError
from agent_core.services.tools.tool_auth import is_user_not_connected, with_category_token
from agent_core.core.prompt_config import PromptConfig
from agent_core.core.errors import AgentError, ErrorCode, error_log_fields

logger = get_logger(__name__)


class MCPToolNotFoundError(AgentError):
    """Raised when a tool_call names a tool absent from the bound tools for this turn."""

    def __init__(self, tool_name: str):
        super().__init__(
            f"Tool '{tool_name}' not found in bound_tools",
            error_code=ErrorCode.MCP_TOOL_NOT_FOUND,
            context={"tool_name": tool_name},
        )

# Mapping of MCP server/tool name substrings to integration system names.
# Used to classify agentic actions by target system for observability.
_SYSTEM_PATTERNS: list[tuple[str, str]] = [
    ("workday", "Workday"),
    ("servicenow", "ServiceNow"),
    ("snow", "ServiceNow"),
    ("okta", "OktaIdentity"),
    ("kendra", "Kendra"),
]


def _classify_system(tool_name: str, skill_config: dict | None = None) -> str:
    """Classify a tool call by target integration system."""
    name_lower = tool_name.lower()
    for pattern, system in _SYSTEM_PATTERNS:
        if pattern in name_lower:
            return system
    # Fall back to skill category_name if available
    if skill_config:
        return skill_config.get("category_name") or "unknown"
    return "unknown"


def _is_kendra_tool(tool_name: str) -> bool:
    """Return True for the Kendra retrieval MCP tool."""
    return "kendra" in tool_name.lower()


# Content for a sibling tool_call that is deferred when another call in the same
# AIMessage required HITL review. We serialize HITL one decision per turn (the
# plain-message resume bridge carries a single decision), so siblings are NOT
# executed here — they get a synthetic ToolMessage (preserving the ReAct
# invariant: one ToolMessage per tool_call id) and the model re-issues them on
# the next turn, where they are re-gated individually.
_DEFERRED_TOOL_MESSAGE = (
    "Deferred — another action in this batch required review and was handled. "
    "Re-issue this call now if it is still needed."
)


def _deferred_tool_messages(tool_calls: list, exclude_id: str) -> list[ToolMessage]:
    """Synthesize deferred ToolMessages for every tool_call except ``exclude_id``."""
    return [
        ToolMessage(
            content=_DEFERRED_TOOL_MESSAGE,
            tool_call_id=tc["id"],
            name=tc["name"],
        )
        for tc in tool_calls
        if tc["id"] != exclude_id
    ]


class ExecuteMCPToolNode:
    def __init__(self, loader: SkillLoader):
        self.loader = loader

    async def __call__(
        self,
        state: dict,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        logger.debug("ExecuteMCPToolNode started")
        ensure_request_context(state)

        # access_token from config["configurable"] under the "__"-prefixed key
        # ("__access_token") so it is excluded from LangSmith trace metadata.
        # ref_id and user identity from runtime.context.
        # MUST NOT be cached on self — this node instance is shared across requests.
        access_token = (config or {}).get("configurable", {}).get("__access_token")
        user_context = None
        ref_id = None
        usr_email = ""
        skill_id = str((state.get("active_skill") or {}).get("skill_id", "") or "")
        if runtime and runtime.context:
            ref_id = runtime.context.get("ref_id")
            user_meta = runtime.context.get("user_meta") or {}
            usr_email = user_meta.get("email") or runtime.context.get("user_id") or ""
            if access_token and ref_id:
                user_context = {
                    "access_token": access_token,
                    "ref_id": ref_id,
                    "skill_id": skill_id,
                }
        user_context = with_category_token(
            user_context, config, access_token=access_token, ref_id=ref_id, skill_id=skill_id
        )

        # Find the last AIMessage that contains tool_calls and execute ALL of them.
        tool_calls: list = []
        for msg in reversed(state.get("skill_messages") or []):
            if isinstance(msg, AIMessage) and hasattr(msg, "tool_calls") and msg.tool_calls:
                tool_calls = list(msg.tool_calls)
                break

        if not tool_calls:
            logger.error("No tool_call found in messages")
            return {"pending_hitl": None}

        # ── HITL resume: targeted resolution ──────────────────────────────
        # If the outer graph just resolved a HITL pause, pending_hitl carries
        # the operator's decision for ONE specific tool_call. We apply that
        # decision to the target call only and defer every sibling — preserving
        # the ReAct invariant (one ToolMessage per tool_call id) without ever
        # running an unreviewed sibling. `approved` runs the target via MCP
        # (handled below by narrowing tool_calls_to_run); the other statuses
        # synthesize a ToolMessage with no MCP call.
        pending = state.get("pending_hitl") or {}
        pending_status = pending.get("status") if isinstance(pending, dict) else None
        pending_kind = pending.get("kind") if isinstance(pending, dict) else None
        pending_call_id = pending.get("tool_call_id") if isinstance(pending, dict) else None
        # Resume text rides on the HitlRecord itself; no parallel field.
        resume_text = (pending.get("resume_text") if isinstance(pending, dict) else "") or ""

        # Default: run every call (auto-approved batch / fresh turn), defer none.
        tool_calls_to_run = tool_calls
        deferred_calls: list = []

        if pending_status in {"approved", "answered", "responded", "rejected"} and pending_call_id:
            target = next((tc for tc in tool_calls if tc["id"] == pending_call_id), None)

            if target is None:
                # Decision present but its tool_call is gone (history not
                # preserved). Don't run anything unreviewed: defer all calls and
                # let the model re-issue. Keeps the invariant (every id answered).
                logger.warning(
                    "HITL resume: pending tool_call_id=%r not found — deferring all calls",
                    pending_call_id,
                )
                return {
                    "skill_messages": _deferred_tool_messages(tool_calls, exclude_id=""),
                    "pending_hitl": _CLEAR,
                    "consecutive_errors": 0,
                    "last_turn_tool_calls": [
                        {"name": tc["name"], "status": "deferred"} for tc in tool_calls
                    ],
                }

            if pending_status in {"answered", "responded", "rejected"}:
                # No MCP call — synthesize the target's result, defer siblings.
                if pending_status == "answered":
                    # In-skill ask_user: if the user changed topic instead of
                    # answering, don't feed the unrelated reply back as the missing
                    # detail. Tell the model so it doesn't fabricate or misuse it.
                    # (Full mid-skill re-route to another skill is a follow-up; here
                    # we degrade gracefully without corrupting the tool's args.)
                    if pending_kind == "ask_user" and is_topic_change(
                        pending.get("question", ""), resume_text
                    ):
                        content = (
                            "The user did not answer the question — they asked about "
                            f'something else: "{resume_text}". Do NOT treat this as the '
                            "missing detail or fabricate it. Acknowledge their new request "
                            "and ask whether they'd like to switch to it."
                        )
                        status_label = "topic_changed"
                    else:
                        content = resume_text or "(no answer provided)"
                        status_label = "success"
                elif pending_status == "responded":
                    content = (
                        f"The approver responded with feedback instead of running this tool. "
                        f"Use this guidance to decide your next step:\n{resume_text}"
                        if resume_text
                        else "The approver responded but provided no additional text."
                    )
                    status_label = "responded"
                elif pending_status == "rejected" and pending_kind == "ask_user":
                    # A cancelled form, not a declined tool call: the model must stop the
                    # task instead of calling the next tool with guessed values.
                    content = (
                        "You rejected this action. The user cancelled the form and declined "
                        "to provide the requested details. Do not proceed with this task, do "
                        "not call further tools for it and do not guess the missing values; "
                        "tell the user you stopped because they cancelled."
                    )
                    status_label = "rejected"
                else:  # rejected tool_approval
                    content = (
                        f"You rejected this action. Reason: {resume_text}. "
                        "Do not retry the same call; tell the user clearly that since they "
                        "rejected this action, you have not proceeded with it."
                        if resume_text
                        else "You rejected this action. Do not retry the same call; "
                             "tell the user clearly that since they rejected this action, "
                             "you have not proceeded with it."
                    )
                    status_label = "rejected"

                deferred = _deferred_tool_messages(tool_calls, exclude_id=target["id"])
                logger.info(
                    "HITL resume short-circuit",
                    event_type="hitl_resume",
                    pending_status=pending_status,
                    pending_kind=pending_kind,
                    deferred=len(deferred),
                )
                return {
                    "skill_messages": [
                        ToolMessage(content=content, tool_call_id=target["id"], name=target["name"]),
                        *deferred,
                    ],
                    "pending_hitl": _CLEAR,
                    "consecutive_errors": 0,
                    "last_turn_tool_calls": (
                        [{"name": target["name"], "status": status_label}]
                        + [{"name": tc["name"], "status": "deferred"} for tc in tool_calls
                           if tc["id"] != target["id"]]
                    ),
                }

            else:
                # approved → run ONLY the target via MCP; defer the rest.
                tool_calls_to_run = [target]
                deferred_calls = [tc for tc in tool_calls if tc["id"] != target["id"]]
                logger.info(
                    "HITL resume: approved — running target, deferring siblings",
                    event_type="hitl_resume",
                    pending_status=pending_status,
                    pending_kind=pending_kind,
                    deferred=len(deferred_calls),
                )

        # ── ask_user interception ─────────────────────────────────────────
        # If the LLM emitted an ask_user call, set pending_hitl and exit before
        # touching MCP. The subgraph routes back out via the awaiting status.
        for tc in tool_calls_to_run:
            if tc.get("name") == ASK_USER_TOOL_NAME:
                args = tc.get("args") or {}
                # Accept either the structured `fields` list (select / toggle /
                # date_picker / multi_select support) or the legacy `questions`
                # list (also tolerating a single `question` string). When both
                # are present, `fields` wins.
                fields_arg = args.get("fields")
                if not isinstance(fields_arg, list):
                    fields_arg = None
                questions = clean_questions(args.get("questions") or args.get("question"))
                if not fields_arg and not questions:
                    # Defensive: malformed call. Synthesize a no-op ToolMessage
                    # so the LLM sees an answer for this tool_call_id, and defer
                    # any siblings so no tool_call id is orphaned (ReAct invariant).
                    return {
                        "skill_messages": [
                            ToolMessage(
                                content="ask_user requires a non-empty `fields` or `questions` argument.",
                                tool_call_id=tc["id"],
                                name=ASK_USER_TOOL_NAME,
                            ),
                            *_deferred_tool_messages(tool_calls_to_run, exclude_id=tc["id"]),
                        ],
                        "pending_hitl": _CLEAR,
                        "consecutive_errors": (state.get("consecutive_errors", 0)) + 1,
                        "last_turn_tool_calls": (
                            [{"name": ASK_USER_TOOL_NAME, "status": "error"}]
                            + [{"name": s["name"], "status": "deferred"} for s in tool_calls_to_run
                               if s["id"] != tc["id"]]
                        ),
                    }
                form = build_ask_user_form(
                    questions=questions or None,
                    fields=fields_arg or None,
                )
                # The text fallback (``question``) mirrors the form's field
                # labels so ``fields``-based calls still get a readable prompt
                # for text-only clients.
                question_text = format_questions(
                    [f.get("label") or "" for f in form["fields"]]
                )
                logger.info(
                    "ask_user invoked — pausing for user reply",
                    event_type="ask_user",
                    tool_call_id=tc["id"],
                    question_count=len(form["fields"]),
                    used_fields=bool(fields_arg),
                )
                return {
                    "pending_hitl": {
                        "kind": "ask_user",
                        "tool_call_id": tc["id"],
                        # ``question`` is the text fallback (single or numbered
                        # list); ``form`` carries the structured fields.
                        "question": question_text,
                        "form": form,
                        "status": "awaiting",
                        # Snapshot the pre-pause reasoning trail, as hitl_gate and
                        # followup_check already do for their pauses. The run's step
                        # accumulator is keyed by run_id and resets on resume, so
                        # without this the reasoning that led to asking the user was
                        # unrecoverable and ask_user exchanges rendered with no
                        # thinking trail at all. HumanInputNode stamps it onto the
                        # question message's response_metadata.status_trail.
                        "thinking_steps": get_all_thinking_steps(),
                    },
                }

        agent_name = state.get("agent_name")
        active_skill = state.get("active_skill") or {}
        domain = active_skill.get("category_name") or "unknown"
        active_skill_name = active_skill.get("skill_name") or ""

        # Allowlist for Kendra `source_name` = the skills the intent node admitted
        # to this turn (`available_skills`). This lets the model query sibling
        # sources curated for this intent (e.g. multiple onboarding sources),
        # while preventing it from picking arbitrary source_names. Identity
        # (`usr_email`) is always derived from auth context, never from the model.
        allowed_source_names = {
            s["skill_name"]
            for s in ((state.get("router_result") or {}).get("admitted_skills") or [])
            if s.get("skill_name")
        }
        if active_skill_name:
            allowed_source_names.add(active_skill_name)

        # Deferred siblings (HITL-approved resume narrows execution to the target).
        # They get synthetic ToolMessages so every tool_call id in the AIMessage
        # is answered; the model re-issues them next turn and they re-gate.
        deferred_messages = [
            ToolMessage(content=_DEFERRED_TOOL_MESSAGE, tool_call_id=tc["id"], name=tc["name"])
            for tc in deferred_calls
        ]
        deferred_statuses = [{"name": tc["name"], "status": "deferred"} for tc in deferred_calls]

        # Load tools once for all parallel calls.
        # If tool loading itself fails, return error ToolMessages for every
        # pending tool_call so the LLM doesn't see orphaned tool_call ids.
        try:
            bound_tools, tool_server_map, not_connected_map = await self._get_tools(
                state, user_context=user_context
            )
        except Exception as e:
            logger.exception(
                "Failed to load MCP tools",
                event_type="mcp_load",
                **error_log_fields(e, default_code=ErrorCode.MCP_LOAD_FAILED),
            )
            error_messages = [
                ToolMessage(
                    content=f"Error loading tools: {e}",
                    tool_call_id=tc["id"],
                    name=tc["name"],
                )
                for tc in tool_calls_to_run
            ]
            return {
                "skill_messages": error_messages + deferred_messages,
                "pending_hitl": _CLEAR,
                "consecutive_errors": (state.get("consecutive_errors", 0)) + 1,
                "last_turn_tool_calls": (
                    [{"name": tc["name"], "status": "error"} for tc in tool_calls_to_run]
                    + deferred_statuses
                ),
            }

        names = ", ".join(tc["name"] for tc in tool_calls_to_run)
        logger.info(f"Executing {len(tool_calls_to_run)} MCP tool call(s): {names}")

        # Execute the runnable tool_calls concurrently. Each returns (ToolMessage, success).
        results = await asyncio.gather(
            *(
                self._run_one(
                    tc, bound_tools, active_skill, domain, agent_name,
                    allowed_source_names=allowed_source_names,
                    active_skill_name=active_skill_name,
                    usr_email=usr_email,
                    tool_server_map=tool_server_map,
                    not_connected_map=not_connected_map,
                )
                for tc in tool_calls_to_run
            ),
            return_exceptions=False,
        )

        tool_messages = [tm for tm, _ in results]
        any_failure = any(not ok for _, ok in results)

        if any_failure:
            consecutive = state.get("consecutive_errors", 0) + 1
        else:
            consecutive = 0  # reset on full success

        # A2UI: a tool asked the client to render a domain-owned component (e.g.
        # Revenue AI's engagement form). It is content for this turn's answer,
        # not a pause — collect it (tagged with the skill, so the client can pin
        # the submission back here) and let after_execute_tool end the skill.
        skill_id = str((state.get("active_skill") or {}).get("skill_id") or "")
        a2ui_components = []
        for tool_call, (result, ok) in zip(tool_calls_to_run, results):
            payload = extract_a2ui_payload(result.content) if ok else None
            if payload is None:
                continue
            logger.info(
                "A2UI component returned - ending skill for client render",
                event_type="a2ui_component",
                tool_name=tool_call["name"],
                tool_call_id=tool_call["id"],
                scope=payload["scope"],
                component=payload["component"],
            )
            a2ui_components.append({**payload, "skill_id": skill_id})

        update = {
            "skill_messages": tool_messages + deferred_messages,
            # Clear HITL fields: on an approved resume they carried the decision;
            # on a fresh batch they were already absent. _CLEAR is a no-op safety.
            "pending_hitl": _CLEAR,
            "consecutive_errors": consecutive,
            "last_turn_tool_calls": (
                [
                    {"name": tc["name"], "status": "success" if ok else "error"}
                    for tc, (_, ok) in zip(tool_calls_to_run, results)
                ]
                + deferred_statuses
            ),
        }
        if a2ui_components:
            update["a2ui_components"] = a2ui_components
        return update

    async def _run_one(
        self,
        tool_call: dict,
        bound_tools: list,
        active_skill: dict,
        domain: str,
        agent_name: Optional[str],
        allowed_source_names: Optional[set[str]] = None,
        active_skill_name: str = "",
        usr_email: str = "",
        tool_server_map: Optional[dict] = None,
        not_connected_map: Optional[dict] = None,
    ) -> tuple[ToolMessage, bool]:
        """Execute a single tool call with full logging/metrics. Returns (ToolMessage, success)."""
        tool_name = tool_call["name"]
        tool_args = dict(tool_call["args"])  # copy — never mutate the original
        tool_call_id = tool_call["id"]
        system = _classify_system(tool_name, active_skill)
        tool_server_name = (tool_server_map or {}).get(tool_name, "")

        # Kendra retrieval tool: validate model-supplied `source_name` against
        # the intent allowlist (skills admitted to this turn). Identity
        # (`usr_email`) is always overridden from auth context — never trust
        # the model with PII routing.
        if _is_kendra_tool(tool_name):
            tool_args["usr_email"] = usr_email
            requested_source = tool_args.get("source_name")
            allowed = allowed_source_names or set()
            if requested_source not in allowed:
                logger.warning(
                    "Kendra source_name not in intent allowlist — clamping",
                    requested=requested_source,
                    allowed=sorted(allowed),
                    clamped_to=active_skill_name,
                )
                tool_args["source_name"] = active_skill_name

        mcp_start = time.time()
        try:
            # If this tool's server failed to load because the connector isn't
            # connected for this user, short-circuit with a typed exception so
            # the LLM gets a precise "X not connected" message rather than the
            # generic "tool unavailable" fallback (which invites hallucination).
            # Keyed by tool_name (not tool_server_name): tool_server_map only
            # holds successfully loaded tools, so a failed server's tools have
            # tool_server_name="" and would miss the lookup.
            nc_info = (not_connected_map or {}).get(tool_name)
            if nc_info:
                raise MCPNotConnectedError(
                    connector_id=nc_info.get("connector_id") or nc_info.get("server_name") or tool_name,
                    reason=nc_info.get("not_connected_reason") or "connector not connected",
                    status=nc_info.get("status"),
                )

            result = await self._execute(
                tool_name,
                tool_args,
                tool_call_id,
                bound_tools,
            )
            mcp_latency_ms = round((time.time() - mcp_start) * 1000)
            result_str = result if isinstance(result, str) else json.dumps(result, default=str)

            logger.info("MCP tool call completed",
                event_type="mcp_call",
                mcp_tool_name=tool_name,
                tool_server_name=tool_server_name,
                latency_ms=mcp_latency_ms,
                status_code=200,
                result_chars=len(result_str),
                tool_args_keys=list(tool_args.keys()),
                skill_name=active_skill.get("skill_name"),
                skill_id=active_skill.get("skill_id"),
                domain=domain,
                system=system,
            )
            logger.info("agentic_action",
                event_id=str(uuid.uuid4()),
                event_type="agentic_action",
                event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                tags="business",
                payload={
                    "action_type": "tool_call",
                    "system": system,
                    "success": True,
                    "tool_name": tool_name,
                    "tool_server_name": tool_server_name,
                    "latency_ms": mcp_latency_ms,
                    "domain": domain,
                },
            )
            emit_metric("AgenticAction", 1, unit="Count", dimensions={"system": system, "success": "true"})
            emit_metric("MCPCallLatency", mcp_latency_ms, unit="Milliseconds", dimensions={"mcp_name": tool_name, "domain": domain, "status_code": "200"})
            emit_counter("MCPCallCount", dimensions={"mcp_name": tool_name, "system": tool_server_name, "domain": domain, "status_code": "200"})
            emit_metric("IntegrationStatus", 1, unit="Count", dimensions={"system": system, "tool_name": tool_name})

            return ToolMessage(
                content=result_str,
                tool_call_id=tool_call_id,
                name=tool_name,
            ), True

        except MCPNotConnectedError as e:
            mcp_latency_ms = round((time.time() - mcp_start) * 1000)
            logger.warning("MCP tool call skipped — connector not connected",
                event_type="mcp_call",
                mcp_tool_name=tool_name,
                tool_server_name=tool_server_name,
                connector_id=e.connector_id,
                reason=e.reason,
                latency_ms=mcp_latency_ms,
                status_code=424,
                skill_name=active_skill.get("skill_name"),
                skill_id=active_skill.get("skill_id"),
                domain=domain,
                system=system,
            )
            logger.warning("agentic_action",
                event_id=str(uuid.uuid4()),
                event_type="agentic_action",
                event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                tags="business",
                payload={
                    "action_type": "tool_call",
                    "system": system,
                    "success": False,
                    "tool_name": tool_name,
                    "tool_server_name": tool_server_name,
                    "latency_ms": mcp_latency_ms,
                    "error": f"connector_not_connected: {e.connector_id}",
                    "domain": domain,
                },
            )
            # No metrics here — connector-not-connected is an expected, per-user
            # condition, not an MCP call failure. Emitting MCPCallCount with a
            # non-200 status_code fed a Splunk error_rate_pct alert on `system`,
            # which false-triggers whenever many users haven't connected an app.
            if not is_user_not_connected(e.status):
                push_thinking_step(
                    "execute_tool",
                    f"{e.connector_id} integration is temporarily unavailable",
                )
                return ToolMessage(
                    content=(
                        f"The '{e.connector_id}' integration is temporarily unavailable due to a "
                        f"system error. DO NOT answer this question from prior knowledge, prior "
                        f"tool results, or general world knowledge, and DO NOT invent or "
                        f"fabricate any data. Tell the user plainly that {e.connector_id} is "
                        f"temporarily unavailable and suggest a fallback (portal, team, manual "
                        f"ticket). Do NOT ask them to reconnect the application."
                    ),
                    tool_call_id=tool_call_id,
                    name=tool_name,
                ), False

            push_thinking_step(
                "execute_tool",
                f"{e.connector_id} integration is not connected — informing user",
            )

            return ToolMessage(
                content=(
                    f"The '{e.connector_id}' integration is not connected for this user. "
                    f"DO NOT answer this question from prior knowledge, prior tool results, "
                    f"or general world knowledge, and DO NOT invent or fabricate any data. "
                    f"Tell the user: \"It seems your query requires {e.connector_id} and it's "
                    f"not connected. Could you connect this application? If already connected, "
                    f"please try reconnecting the app and/or try again after a few minutes!\""
                ),
                tool_call_id=tool_call_id,
                name=tool_name,
            ), False

        except ToolException as e:
            # The MCP server received and processed the call, then rejected it
            # (isError=True) — e.g. schema/validation errors, "not found",
            # "duplicate", other business-rule rejections. Unlike a transport
            # failure, this means the server definitively did NOT apply any
            # side effect, so it's always safe to hand the model the exact
            # rejection reason and let it retry with corrected arguments —
            # never fabricate a fix, just relay what the server said.
            mcp_latency_ms = round((time.time() - mcp_start) * 1000)
            logger.warning("MCP tool call rejected by server",
                event_type="mcp_call",
                mcp_tool_name=tool_name,
                tool_server_name=tool_server_name,
                latency_ms=mcp_latency_ms,
                status_code=400,
                skill_name=active_skill.get("skill_name"),
                skill_id=active_skill.get("skill_id"),
                domain=domain,
                system=system,
                error_code=ErrorCode.MCP_TOOL_REJECTED.value,
                error_class=type(e).__name__,
                error=str(e),
            )
            logger.warning("agentic_action",
                event_id=str(uuid.uuid4()),
                event_type="agentic_action",
                event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                tags="business",
                payload={
                    "action_type": "tool_call",
                    "system": system,
                    "success": False,
                    "tool_name": tool_name,
                    "tool_server_name": tool_server_name,
                    "latency_ms": mcp_latency_ms,
                    "error": str(e),
                    "error_code": ErrorCode.MCP_TOOL_REJECTED.value,
                    "domain": domain,
                },
            )
            # status_code=400 (not 500) — the tool IS available and responded;
            # only the specific call was rejected. Keeps this out of the same
            # error_rate_pct bucket as genuine outages (see the no-metrics note
            # on MCPNotConnectedError above for why that distinction matters).
            emit_metric("AgenticAction", 1, unit="Count", dimensions={"system": system, "success": "false"})
            emit_metric("MCPCallLatency", mcp_latency_ms, unit="Milliseconds", dimensions={"mcp_name": tool_name, "domain": domain, "status_code": "400"})
            emit_counter("MCPCallCount", dimensions={"mcp_name": tool_name, "system": tool_server_name, "domain": domain, "status_code": "400"})

            push_thinking_step(
                "execute_tool",
                f"{tool_name} rejected the request — reviewing the error to retry",
            )

            return ToolMessage(
                # NEW message on PR 668- conflict solving from PR 688 by Akash: relay the MCP server's rejection reason
                # directly with broad instructions to the model. This lets the model see
                # the exact error and decide whether it can fix the arguments and retry,
                # or gracefully degrade. The original PR 688 hard-coded instructions that
                # could contradict the server's rejection reason, risking hallucination.
                content = (
                    f"The `{tool_name}` call raised an error:\n```{e}```\n"
                    "Review the error message above. If the error message indicates that it "
                    "can be fixed using prior context, fix it and retry the call."
                ),

                tool_call_id=tool_call_id,
                name=tool_name,
            ), False

        except Exception as e:
            mcp_latency_ms = round((time.time() - mcp_start) * 1000)
            fields = error_log_fields(e, default_code=ErrorCode.MCP_CALL_FAILED)
            logger.exception("MCP tool call failed",
                event_type="mcp_call",
                mcp_tool_name=tool_name,
                tool_server_name=tool_server_name,
                latency_ms=mcp_latency_ms,
                status_code=500,
                skill_name=active_skill.get("skill_name"),
                skill_id=active_skill.get("skill_id"),
                domain=domain,
                system=system,
                **fields,
            )
            logger.warning("agentic_action",
                event_id=str(uuid.uuid4()),
                event_type="agentic_action",
                event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                tags="business",
                payload={
                    "action_type": "tool_call",
                    "system": system,
                    "success": False,
                    "tool_name": tool_name,
                    "tool_server_name": tool_server_name,
                    "latency_ms": mcp_latency_ms,
                    "error": fields["error"],
                    "error_code": fields["error_code"],
                    "domain": domain,
                },
            )
            emit_metric("AgenticAction", 1, unit="Count", dimensions={"system": system, "success": "false"})
            emit_metric("MCPCallLatency", mcp_latency_ms, unit="Milliseconds", dimensions={"mcp_name": tool_name, "domain": domain, "status_code": "500"})
            emit_counter("MCPCallCount", dimensions={"mcp_name": tool_name, "system": tool_server_name, "domain": domain, "status_code": "500"})
            emit_metric("IntegrationStatus", 0, unit="Count", dimensions={"system": system, "tool_name": tool_name})

            graceful_msg = PromptConfig.MCP_FAILURE_MESSAGE.format(tool_name=tool_name)
            push_thinking_step("execute_tool", graceful_msg)

            return ToolMessage(
                content=(
                    f"Tool {tool_name} is temporarily unavailable. "
                    "You may answer from your existing context or policy knowledge."
                ),
                tool_call_id=tool_call_id,
                name=tool_name,
            ), False

    async def _get_tools(
        self, state: dict, user_context: Optional[dict] = None
    ) -> tuple[list, dict[str, str], dict[str, dict]]:
        """Recreate MCP tools from skill_tool_configs for this request.

        Returns (tools, {tool_name: tool_server_name}, {tool_name: not_connected_info})
        — the third element maps each requested tool name (from a failed server's
        requested_tools) to the loader's failed_servers entry when the failure
        was a not-connected case, so callers can short-circuit tool execution
        with a precise anti-hallucination message instead of a generic "tool
        not found" error. Keyed by tool_name (not server_name) because
        tool_server_map only contains successfully loaded tools — a failed
        server's tools have no entry there, so a server-name keyed lookup
        would never resolve.

        NOT cached on self: this node instance is shared across concurrent user
        requests, and MCP tools carry the initiating user's auth header in their
        HTTP session. Caching on the instance would leak one user's bearer token
        to another request. Upstream MCPClient / langchain-mcp-adapters already
        handle connection reuse.
        """
        tool_configs = state.get("skill_tool_configs") or []
        if not tool_configs:
            return [], {}, {}
        tools, tool_server_map, failed_servers = await self.loader.load_tools_with_server_map(
            tool_configs, user_context=user_context
        )
        not_connected_map: dict[str, dict] = {}
        for f in failed_servers:
            if not f.get("not_connected"):
                continue
            for tn in (f.get("requested_tools") or []):
                if tn:
                    not_connected_map[tn] = f
        logger.debug(
            f"Recreated {len(tools)} MCP tools for execution; "
            f"not_connected_tools={list(not_connected_map.keys())}"
        )
        return tools, tool_server_map, not_connected_map

    async def _execute(
        self,
        tool_name: str,
        tool_args: dict,
        tool_call_id: str,
        bound_tools: list,
    ) -> object:
        """Find the matching tool and invoke it with the MCP result artifact."""
        for tool in bound_tools:
            if tool.name == tool_name:
                result = await tool.ainvoke(
                    {
                        "type": "tool_call",
                        "id": tool_call_id,
                        "name": tool_name,
                        "args": tool_args,
                    }
                )

                if isinstance(result, ToolMessage):
                    artifact = result.artifact
                    if isinstance(artifact, dict):
                        structured_content = artifact.get("structured_content")
                        if structured_content is not None:
                            if (
                                isinstance(structured_content, dict)
                                and len(structured_content) == 1
                                and isinstance(structured_content.get("result"), str)
                            ):
                                return structured_content["result"]
                            return structured_content

                    return result.content

                return result

        raise MCPToolNotFoundError(tool_name)
