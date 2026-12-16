"""
Model Node — Invokes LLM with tool-binding in the skill ReAct loop.

Responsibilities:
  1. Get LLM — recreate from skill_prompt_name (or use default)
  2. Load MCP tools — recreate from skill_tool_configs (cached after first iteration)
  3. Bind tools: llm.bind_tools(tools)
  4. Invoke LLM with per-skill isolated message list
  5. Increment iteration_count

IMPORTANT: Live LLM and MCP tool objects are NEVER stored in state — they can't
be pickled by LangGraph's checkpointer. Instead, state holds serializable config
(skill_prompt_name, skill_tool_configs) and this node recreates the live objects.
Objects are cached on the node instance for the duration of the ReAct loop.

Called repeatedly in the inner ReAct loop until:
  - LLM returns no tool_calls (natural exit → collect_result)
  - iteration_count hits MAX_ITERATIONS (→ collect_result via routing)
"""
import json
import time
from typing import Optional
from pydantic import BaseModel, Field, ValidationError
from langchain_aws import ChatBedrockConverse
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime
from agent_core.graph.state import UserContext
from agent_core.core.llm import get_skill_llm, astream_to_message
from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.prompt_config import PromptConfig
from agent_core.services.prompts import PromptService
from agent_core.services.tools.tool_auth import with_category_token
from agent_core.utils.text import (
    outer_turns,
    inject_user_info_into_system_messages,
    inject_utc_date_into_system_messages,
    normalize_content,
    resolve_user_info,
)
from observability import get_logger, ensure_request_context, emit_metric

logger = get_logger(__name__)

MAX_ITERATIONS = PromptConfig.MAX_SKILL_ITERATIONS

# Must satisfy CollectResultNode's text-based error heuristic
# (skill_subgraph.py: `answer.startswith("Error") or "unable to complete" in
# answer.lower()`) — via "unable to complete", matching the MAX_ITERATIONS
# fallback's phrasing below — so a genuine provider/parse failure here is
# classified as skill_status="error" (routes postprocess to "escalated", not
# "resolved") instead of silently reading as a normal successful answer.
_NO_ANSWER_FALLBACK = (
    "I was unable to complete this request — could you try rephrasing your "
    "question?"
)


class _NoToolAnswer(BaseModel):
    # Single prose field forecloses the model narrating/faking an action it
    # has no tool to actually perform (stalling text or fabricated tool-call
    # markup) when model_node has nothing bound.
    #
    # Do not remove the double-quote rule. Bedrock constrained decoding ends
    # the JSON string at an unescaped `"`. The answer is then cut off, but the
    # JSON is valid and the stop reason is `end_turn`, so no error occurs.
    answer: str = Field(
        description="The final natural-language reply to the caller. Plain "
        "prose only — no tool-call syntax, no XML/markup tags, no promise of "
        "a future action you cannot perform in this turn. Do not use the "
        'straight double-quote character (") in this text. Use single quotes '
        "or curly quotes (“ ”) for quoted phrases and examples."
    )


# Bedrock's native structured-output request field (NOT forced/emulated
# tool-calling). Built once — the schema never varies — and bound onto a
# ChatBedrockConverse LLM per-call in the no-tools branch below, so the call
# can still go through astream_to_message like every other model_node
# invocation. langchain_aws's own with_structured_output(method="json_schema")
# does the equivalent bind but only exposes a non-streaming .ainvoke()
# wrapper, which loses incremental thinking/answer output and is bounded by
# the per-chunk (not per-response) read timeout — see astream_to_message's
# docstring and llm.py's Bedrock client config for why a whole-response call
# can time out on a long answer. This is Bedrock-specific: `output_config` is
# not a real request parameter for other providers (e.g. ChatOpenAI forwards
# unknown bind() kwargs straight into the API payload), so a skill whose
# LangSmith-pulled model is a non-Bedrock LLM must go through that provider's
# own with_structured_output instead — see _bind_no_tool_schema below.
_NO_TOOL_ANSWER_SCHEMA = _NoToolAnswer.model_json_schema()
_NO_TOOL_ANSWER_SCHEMA["additionalProperties"] = False
_NO_TOOL_OUTPUT_CONFIG = {
    "textFormat": {
        "type": "json_schema",
        "structure": {
            "jsonSchema": {
                "schema": json.dumps(_NO_TOOL_ANSWER_SCHEMA),
                "name": "_NoToolAnswer",
                "description": "Structured answer for a turn with no tools bound.",
            }
        },
    }
}


def _extract_text(content) -> str:
    """Flatten an AIMessage's `.content` into plain text.

    Bedrock adaptive-thinking responses interleave `reasoning_content` blocks
    with the actual answer; only the `text` blocks (or a bare string) are the
    model's structured-output JSON.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            item.get("text", "")
            for item in content
            if isinstance(item, dict) and item.get("type") == "text"
        )
    return str(content)


def _bind_no_tool_schema(llm, *, disable_thinking: bool = False):
    """Bind the `_NoToolAnswer` structured-output constraint onto `llm`,
    dispatching on its actual provider class.

    `disable_thinking` turns adaptive thinking off for this call only. It
    applies to `ChatBedrockConverse` only, because other providers have no
    equivalent setting here.

    `ChatBedrockConverse` gets the native `output_config` bind (verified
    stream-compatible — see the comment above `_NO_TOOL_OUTPUT_CONFIG`). Any
    other provider (e.g. `ChatOpenAI`, when a skill's LangSmith-pulled model
    isn't Bedrock) falls back to that provider's own
    `with_structured_output(..., method="json_schema", include_raw=True)` —
    the same convention hitl_gate.py/followup_check.py already use — which
    OpenAI implements via a normal `astream`-compatible runnable (its
    `response_format` mechanism has no equivalent to Bedrock's forced-tool-
    choice/thinking pitfall that ruled out that helper for Bedrock). `method`
    is passed explicitly rather than relying on each provider/version's
    default, which can resolve to `"function_calling"` (`langchain_core`'s
    base default) instead of the schema-only, no-tool-calling constraint this
    guard exists to enforce.
    """
    if isinstance(llm, ChatBedrockConverse):
        if disable_thinking:
            # Per-call fields override the client's adaptive-thinking fields.
            return llm.bind(
                output_config=_NO_TOOL_OUTPUT_CONFIG,
                additional_model_request_fields={"thinking": {"type": "disabled"}},
            )
        return llm.bind(output_config=_NO_TOOL_OUTPUT_CONFIG)
    return llm.with_structured_output(
        _NoToolAnswer, method="json_schema", include_raw=True
    )


# Attempts with the configured thinking mode. When thinking is on, one more
# attempt runs with thinking off.
_NO_TOOL_ANSWER_ATTEMPTS = 2


class _UnusableAnswer(ValueError):
    """The structured answer is invalid JSON or contains no answer text."""


def _thinking_is_on(llm) -> bool:
    fields = getattr(llm, "additional_model_request_fields", None) or {}
    return (fields.get("thinking") or {}).get("type") in ("adaptive", "enabled")


def _require_usable(parsed: _NoToolAnswer) -> _NoToolAnswer:
    # With adaptive thinking, the model sometimes writes a placeholder such as
    # "...", "" or a lead-in like "as follows:..." and ends the turn. The real
    # answer then stays in a later thinking block. The schema accepts these
    # answers, so check here.
    if not any(ch.isalnum() for ch in parsed.answer):
        raise _UnusableAnswer(f"_NoToolAnswer answer has no text: {parsed.answer[:20]!r}")
    if parsed.answer.rstrip().endswith(("...", "…")):
        raise _UnusableAnswer(f"_NoToolAnswer answer ends with an ellipsis: {parsed.answer[-40:]!r}")
    # It can also write a literal `}` inside the string where it tries to end
    # the JSON or start a new paragraph, then repeat the answer (BTGAI-4209).
    # Balanced braces, such as `${user.login}`, are real content.
    if parsed.answer.count("}") > parsed.answer.count("{"):
        raise _UnusableAnswer(f"_NoToolAnswer answer has a stray closing brace: {parsed.answer[:60]!r}")
    return parsed


async def _no_tool_answer_attempt(llm, messages, *, disable_thinking: bool, thinking_message_id):
    """Run one structured-output call. Raise `_UnusableAnswer` for a bad answer."""
    structured_llm = _bind_no_tool_schema(llm, disable_thinking=disable_thinking)
    if isinstance(llm, ChatBedrockConverse):
        # Bedrock's native output_config bind is astream-compatible — keeps
        # the per-chunk timeout and incremental thinking-step output that a
        # blocking .ainvoke() would forgo (see _bind_no_tool_schema).
        raw_response = await astream_to_message(
            structured_llm,
            messages,
            thinking_node="model_node",
            thinking_message_id=thinking_message_id,
        )
        try:
            parsed = _NoToolAnswer.model_validate_json(_extract_text(raw_response.content))
        except ValidationError as e:
            raise _UnusableAnswer("_NoToolAnswer parsing failed") from e
        return _require_usable(parsed), raw_response.usage_metadata, raw_response.response_metadata

    # Non-Bedrock providers (e.g. ChatOpenAI, when a skill's LangSmith-pulled
    # model isn't Bedrock) go through their own with_structured_output — no
    # Bedrock-specific per-chunk-timeout config applies to them, so the
    # blocking .ainvoke() this implies is not the hazard it would be for
    # Bedrock.
    raw_result = await structured_llm.ainvoke(messages)
    parsed = raw_result["parsed"]
    if parsed is None:
        raise _UnusableAnswer("_NoToolAnswer parsing failed") from raw_result["parsing_error"]
    usage = getattr(raw_result["raw"], "usage_metadata", None)
    response_metadata = getattr(raw_result["raw"], "response_metadata", None) or {}
    return _require_usable(parsed), usage, response_metadata


async def _invoke_no_tool_answer(llm, messages, *, thinking_message_id, skill_id):
    """Get a usable `_NoToolAnswer`, retrying only when the answer is unusable.

    Transport and bind errors are not retried. The caller handles them, and
    also handles the `_UnusableAnswer` from the last attempt.
    """
    plan = [False] * _NO_TOOL_ANSWER_ATTEMPTS
    if isinstance(llm, ChatBedrockConverse) and _thinking_is_on(llm):
        plan.append(True)
    for attempt, disable_thinking in enumerate(plan, start=1):
        try:
            return await _no_tool_answer_attempt(
                llm,
                messages,
                disable_thinking=disable_thinking,
                thinking_message_id=thinking_message_id,
            )
        except _UnusableAnswer as e:
            if attempt == len(plan):
                raise
            logger.warning(
                "Model node structured answer unusable — retrying",
                event_type="llm_answer_retry",
                node_name="model_node",
                phase="skill",
                skill_id=skill_id,
                attempt=attempt,
                next_attempt_thinking="disabled" if plan[attempt] else "unchanged",
                reason=str(e),
            )
            emit_metric("LLMAnswerRetry", 1, unit="Count", dimensions={"node_name": "model_node"})


# Module-level cache for LangSmith-pulled models, keyed by prompt_name.
# Shared across all ModelNode instances. Contains NO auth material — models
# are stateless LLM clients. Tools are NEVER cached here (they carry
# per-user auth headers and must be rebuilt per request).
_model_cache: dict = {}


def _has_kendra_tool(tools: list) -> bool:
    """Return True if any bound tool is the Kendra retrieval MCP tool."""
    for t in tools or []:
        name = getattr(t, "name", "") or ""
        if "kendra" in name.lower():
            return True
    return False


def _has_udp_rag_tool(tool_configs: list) -> bool:
    """Return True if any skill tool config points at the UDP RAG MCP endpoint (/udp/rag)."""
    for tc in tool_configs or []:
        url = (tc.get("tool_server_url") or "").lower()
        if "/udp/rag" in url:
            return True
    return False


def _build_rag_query_guidelines() -> str:
    """Return RAG query formatting guidelines for injection when a retrieval tool is bound."""
    return "\n\n" + PromptConfig.RAG_QUERY_GUIDELINES


def _build_retrieval_prompt_injection(
    has_kendra: bool,
    has_udp_rag: bool,
    available_skills: list[dict],
    active_skill: dict,
) -> str:
    """Build the system-prompt suffix for whichever retrieval tool is bound.

    The Kendra source catalog (`source_name` values) is Kendra-only — UDP RAG's
    search_knowledge_base has no `source_name` concept (FGA-based collection
    filtering instead), so injecting it there would push the model toward
    unsupported args.
    """
    if not (has_kendra or has_udp_rag):
        return ""
    injection = _build_rag_query_guidelines()
    if has_kendra:
        injection += _build_source_catalog_block(available_skills, active_skill)
    return injection


def _build_source_catalog_block(
    available_skills: list[dict],
    active_skill: dict,
) -> str:
    """Render the list of allowed `source_name` values for KendraAdvancedRAGQuery.

    The intent node populates `available_skills` with the skills admitted to
    this turn (full list on fast path, shortlist on reasoner path). Each
    skill_name is a valid Kendra `source_name`. Returning an empty string
    skips the injection (single-source turns don't need the catalog).
    """
    active_name = active_skill.get("skill_name") or ""

    seen: set[str] = set()
    entries: list[tuple[str, str]] = []
    for s in available_skills or []:
        name = s.get("skill_name")
        if not name or name in seen:
            continue
        seen.add(name)
        desc = (s.get("skill_description") or "").strip()
        entries.append((name, desc))

    if active_name and active_name not in seen:
        entries.append((active_name, (active_skill.get("skill_description") or "").strip()))

    if len(entries) <= 1:
        return ""

    lines = [
        "\n\n## Available knowledge sources (KendraAdvancedRAGQuery `source_name`)",
        "You may set `source_name` to any of the following. Default to "
        f"\"{active_name}\". Switch `source_name` when the question clearly "
        "maps to another listed source. Issuing parallel calls with different "
        "`source_name` values in the same turn is allowed and encouraged when "
        "the user's question spans multiple sources.",
        "",
    ]
    for name, desc in entries:
        if desc:
            lines.append(f"- \"{name}\" — {desc}")
        else:
            lines.append(f"- \"{name}\"")
    return "\n".join(lines)


class ModelNode:
    def __init__(self, loader=None):
        self._loader = loader

    async def _get_llm_and_tools(self, state: dict, user_context: Optional[dict] = None):
        """Resolve LLM + MCP tools for this request.

        LLM is pulled from a module-level `_model_cache` keyed by prompt_name.
        Tools are NEVER cached on the node — they carry the caller's Okta
        bearer in their HTTP session and must be rebuilt per request to
        prevent cross-user token bleed.
        """
        # Derive prompt_name at call time — not stored in state.
        # active_skill["system_prompt_name"] is the DB-set value (if any);
        # fall back to agent_name-derived name, then a hardcoded default.
        active_skill = state.get("active_skill") or {}
        agent_name_for_prompt = state.get("agent_name")
        prompt_name = (
            active_skill.get("system_prompt_name")
            or (PromptService.get_prompt_name(agent_name_for_prompt, "system") if agent_name_for_prompt else None)
            or "default-system-prompt"
        )

        # LLM: check module cache, else pull from LangSmith / fall back to default
        llm = _model_cache.get(prompt_name) if prompt_name else None
        if llm is None:
            if prompt_name and self._loader:
                _, langsmith_model = await self._loader.load_prompt_with_model(prompt_name)
                if langsmith_model:
                    llm = langsmith_model
                    _model_cache[prompt_name] = llm
                    logger.debug(f"Cached LangSmith model for prompt={prompt_name}: {type(llm).__name__}")
                else:
                    llm = await get_skill_llm()
                    logger.debug("Using default LLM fallback")
            else:
                llm = await get_skill_llm()
                logger.debug("Using default LLM fallback (no prompt_name)")

        # Tools: reconnect to MCP servers with this request's user_context.
        _tc = state.get("skill_tool_configs")
        tool_configs = _tc if isinstance(_tc, list) else []
        if tool_configs and self._loader:
            tools = await self._loader.load_tools(tool_configs, user_context=user_context)
            logger.debug(f"Recreated {len(tools)} MCP tools")
        else:
            tools = []

        # Bind the ask_user sentinel for skills with a HITL-gated tool.
        # execute_mcp_tool intercepts the call and routes to HumanInputNode via
        # pending_hitl["kind"]="ask_user".
        # Keep this predicate in lockstep with load_skill's ASK_USER_GUIDANCE gate.
        from agent_core.services.tools.ask_user import ASK_USER_TOOL, skill_supports_ask_user
        if skill_supports_ask_user(tool_configs):
            tools = list(tools) + [ASK_USER_TOOL]

        return llm, tools

    async def __call__(
        self,
        state: dict,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        iteration = state.get("iteration_count", 0)
        logger.debug(f"ModelNode iteration={iteration}")
        ensure_request_context(state)
        agent_name = state.get("agent_name")

        # access_token from config["configurable"] under the "__"-prefixed key
        # ("__access_token") so it is excluded from LangSmith trace metadata.
        # ref_id stays in runtime.context (non-sensitive user identifier)
        user_context = None
        access_token = (config or {}).get("configurable", {}).get("__access_token")
        ref_id = runtime.context.get("ref_id") if runtime and runtime.context else None
        skill_id = str(state.get("router_result", {}).get("skill_id", "") or "")
        if access_token and ref_id:
            user_context = {
                "access_token": access_token,
                "ref_id": ref_id,
                "skill_id": skill_id,
            }
        user_context = with_category_token(
            user_context, config, access_token=access_token, ref_id=ref_id, skill_id=skill_id
        )

        # 1. Get LLM + tools (LLM is module-cached by prompt; tools are per-request)
        llm, tools = await self._get_llm_and_tools(state, user_context=user_context)

        # For hybrid skills, retrieval_executor has already pre-fetched Kendra
        # context and injected it into retrieval_context. Re-binding the Kendra
        # tool here only invites the LLM to re-query the same source, doubling
        # latency with no new information. Drop Kendra from the bound toolset
        # for hybrid skills — action tools (Workday, ServiceNow, etc.) stay.
        if state.get("current_skill_type") == "hybrid" and tools:
            filtered = [
                t for t in tools
                if not any(k in (getattr(t, "name", "") or "").lower()
                           for k in ("kendra", "search_knowledge_base", "udp"))
            ]
            if len(filtered) != len(tools):
                logger.debug(
                    f"Hybrid: dropped {len(tools) - len(filtered)} retrieval tool(s) "
                    f"from model_node binding (pre-fetch already supplied context)"
                )
            tools = filtered

        # Escalation path (load_skill set ``_escalation_synthetic`` on
        # active_skill): the synthetic tool call has already been issued,
        # gated, and run. The next model_node invocation must report the
        # outcome — the system prompt is "Do NOT call the tool again". Drop
        # ALL tools so the LLM has no surface to wander off onto (caught by
        # trace 019ecfee where Kota's KendraSearch tool was bound and the LLM
        # ignored the prompt to make 4 extra searches, drowning the success
        # blob in policy text).
        if (state.get("active_skill") or {}).get("_escalation_synthetic"):
            if tools:
                logger.debug(
                    f"Escalation path: dropped {len(tools)} tool(s) from "
                    f"model_node binding — the LLM must report the outcome only."
                )
            tools = []

        # 2. Bind tools
        llm_with_tools = llm.bind_tools(tools) if tools else llm

        # 3. Build per-skill isolated message list.
        #    skill_messages is private to this subgraph invocation — it starts
        #    fresh each time load_skill runs (SystemMessage first, then any
        #    tool-call/result turns accumulated during this ReAct loop).
        all_msgs = state.get("skill_messages") or []
        skill_slice = list(all_msgs)

        # Inject prior conversation summary into system message so the LLM
        # has context from earlier (now-compressed) turns. This is additive —
        # placed before tool catalog and retrieval context blocks.
        summary_dict = state.get("summary")
        if summary_dict and isinstance(summary_dict, dict) and iteration == 0:
            summary_text = summary_dict.get("summary", "")
            if summary_text and skill_slice and isinstance(skill_slice[0], SystemMessage):
                skill_slice[0] = SystemMessage(
                    content=skill_slice[0].content
                    + "\n\n## Prior Conversation Summary\n"
                    "The following is a compressed summary of earlier conversation turns. "
                    "Use it to understand context the user may reference.\n\n"
                    + summary_text
                )
                logger.debug("Injected conversation summary into system prompt")

        # On the reasoner path, _reasoner_skill_query contains the composed
        # query (query + queries + context) from the reasoner's tool_call.
        # On the fast path it's None, so we fall back to the raw question.
        # resolved_request is consumed by intent_check for routing only —
        # model_node always uses the user's original words so the skill LLM resolves
        # context ("do it again", "create another ticket") from conversation history
        # (injected unconditionally below) rather than from a pre-processed rewrite.
        _skill_query = state.get("_reasoner_skill_query")
        human_content = (
            _skill_query if isinstance(_skill_query, str) else state.get("question", "")
        )

        original_human = HumanMessage(content=human_content)

        # RAG query guidelines: if a retrieval tool is bound, tell the model how
        # to format its query. Without the Kendra source catalog the model
        # defaults to whatever source_name it can guess and our allowlist clamp
        # silently overrides it. Skipped for hybrid skills since retrieval tools
        # are no longer in `tools` (pre-fetch already ran).
        has_kendra = _has_kendra_tool(tools)
        _tc2 = state.get("skill_tool_configs")
        has_udp_rag = _has_udp_rag_tool(_tc2 if isinstance(_tc2, list) else [])
        if iteration == 0 and (has_kendra or has_udp_rag):
            injection = _build_retrieval_prompt_injection(
                has_kendra=has_kendra,
                has_udp_rag=has_udp_rag,
                available_skills=(state.get("router_result") or {}).get("admitted_skills") or [],
                active_skill=state.get("active_skill") or {},
            )
            if injection and skill_slice and isinstance(skill_slice[0], SystemMessage):
                skill_slice[0] = SystemMessage(
                    content=skill_slice[0].content + injection
                )
                logger.debug("Injected RAG guidelines into system prompt", kendra=has_kendra, udp_rag=has_udp_rag)

        # No-tools override: the base system prompt (and the injected identity
        # block below) may still tell the model to "dispatch"/"pull up"/"check
        # with" some system — but with zero tools bound this turn, no such
        # action is possible. Without this, the structured-output schema in
        # step 4 constrains the model to a single prose field but doesn't stop
        # it filling that field with a stalling "let me go check..." sentence
        # instead of an actual answer (confirmed live: ~15% of runs on the
        # benefits skill). State the constraint explicitly so the model
        # answers from what it already has, or asks a clarifying question,
        # instead of narrating a lookup it cannot perform.
        if not tools and skill_slice and isinstance(skill_slice[0], SystemMessage):
            skill_slice[0] = SystemMessage(
                content=skill_slice[0].content
                + "\n\n## No Live Lookup This Turn\n"
                "You have no tool available to call right now. Any pre-fetched "
                "context you were given is everything you have — do not say "
                "you will \"check\", \"pull up\", \"retrieve\", \"dispatch\", or "
                "\"look into\" anything, since no such action will happen after "
                "you respond. Answer directly from what you already have, or if "
                "it's insufficient, say so plainly and ask a clarifying question "
                "— never describe an in-progress or upcoming lookup as your answer."
            )
            logger.debug("Injected no-tools override into system prompt")

        # Dissatisfaction retry hint: nudge the LLM to try a different angle
        if state.get("relation") == "negative_feedback" and iteration == 0:
            if skill_slice and isinstance(skill_slice[0], SystemMessage):
                skill_slice[0] = SystemMessage(
                    content=skill_slice[0].content
                    + "\n\nThe user found the previous answer incomplete or off-target. Focus on the specific aspect they've clarified or corrected, and approach it from a fresh angle rather than repeating what was already said."
                )
                logger.debug("Injected dissatisfaction retry hint into system prompt")

        if skill_slice and isinstance(skill_slice[0], SystemMessage):
            invoke_messages = [skill_slice[0], original_human] + skill_slice[1:]
        else:
            invoke_messages = [original_human] + skill_slice

        # Always include the whole retained conversation history so the skill LLM
        # can resolve context (e.g. "india" after asking about days off, or a
        # "no, change X" refinement) directly from the thread rather than from a
        # pre-processed rewrite. The injected outer history is ephemeral for this
        # invocation and is not persisted into skill_messages.
        #
        # Re-injected on EVERY iteration, not just the first, and stripped to
        # plain Human/AI text by ``conversation_history``. Because the
        # injection is ephemeral, gating it on iteration 0 collapsed the window
        # to [system, raw question, own tool_call, tool_result] as soon as the
        # first tool returned — the model could no longer see where its own
        # tool arguments came from and disowned them (trace 019fc330: the
        # ServiceNow skill got `prepare_hr_case -> ready_to_submit`, then asked
        # the user what case they wanted instead of calling submit_hr_case).
        # The confusion that motivated the gate came from the retrieval payload
        # riding along on those messages, not from the turns themselves — so
        # send the conversation, not the payload.
        #
        # Ordering keeps history BEFORE the current HumanMessage so any
        # tool_use/tool_result pairing later in skill_slice stays adjacent.
        #
        # No window slicing: the summarize node already bounds state["messages"]
        # post-compression (langmem keeps a recent tail and drops older messages
        # into the running summary, which is injected into the system prompt
        # above). Pre-compression we're under the 50k summarize threshold, so
        # injecting all messages is safe.
        outer_messages = state.get("messages", [])
        recent_history, _ = outer_turns(
            outer_messages, exclude_text=normalize_content(human_content)
        )
        if recent_history:
            # Insert history after SystemMessage, before the current HumanMessage
            if invoke_messages and isinstance(invoke_messages[0], SystemMessage):
                # Amend grounding rules: allow the model to supplement with
                # conversation history when PRE-FETCHED CONTEXT is insufficient.
                # History does not override retrieved context — it fills gaps
                # and avoids redundant tool calls for data already in the thread.
                invoke_messages[0] = SystemMessage(
                    content=invoke_messages[0].content
                    + "\n\n## Conversation History\n"
                    "Prioritize PRE-FETCHED CONTEXT when it covers the question. "
                    "If the retrieved context does not address what was asked, "
                    "you may use details the user stated or tool results already "
                    "present in the CONVERSATION HISTORY below rather than calling "
                    "tools to re-fetch them. Do not use conversation history to "
                    "override retrieved context, and never treat your own earlier "
                    "policy or procedure statements as evidence — they are not sources."
                )
                invoke_messages = [invoke_messages[0]] + recent_history + invoke_messages[1:]
            else:
                invoke_messages = recent_history + invoke_messages
            logger.debug(f"Injected {len(recent_history)} history messages",
                         iteration=iteration)

        # Inject user_info into the SystemMessage for this LLM call only.
        # NOT saved in skill_messages / chat history — ephemeral per-invocation.
        # ``resolve_user_info`` prefers the SetupNode-cached value and falls
        # back to deriving from ``user_meta`` when the cache is absent (HITL
        # resume path: LangGraph creates a fresh Runtime, SetupNode doesn't
        # re-fire, so the cache is empty but user_meta is still guaranteed).
        user_info = resolve_user_info(runtime)
        invoke_messages = inject_user_info_into_system_messages(invoke_messages, user_info)
        invoke_messages = inject_utc_date_into_system_messages(invoke_messages)

        # 4. Invoke LLM
        _llm_start = time.time()
        if tools:
            try:
                response = await astream_to_message(
                    llm_with_tools,
                    invoke_messages,
                    thinking_node="model_node",
                    thinking_message_id=(lambda m: m if isinstance(m, str) else None)(state.get("_thinking_message_id")),
                )
            except Exception as e:
                _llm_latency_ms = round((time.time() - _llm_start) * 1000)
                logger.exception("Model node LLM invocation failed",
                    event_type="llm_invocation",
                    node_name="model_node",
                    phase="skill",
                    skill_id=skill_id,
                    latency_ms=_llm_latency_ms,
                    **error_log_fields(e, default_code=ErrorCode.LLM_INVOCATION_FAILED),
                )
                emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "model_node"})
                raise
        else:
            # No tools bound (hybrid answer-from-context, or escalation-
            # report): constrain output to _NoToolAnswer so the model can't
            # narrate/fake a "dispatch" it has no tool to perform, instead of
            # leaving it free to stall or hallucinate fake tool-call markup
            # as plain text. _bind_no_tool_schema dispatches on the LLM's
            # actual provider class — see its docstring for why Bedrock and
            # everything else need different mechanisms here.
            try:
                parsed, usage, response_metadata = await _invoke_no_tool_answer(
                    llm,
                    invoke_messages,
                    thinking_message_id=(lambda m: m if isinstance(m, str) else None)(state.get("_thinking_message_id")),
                    skill_id=skill_id,
                )
            except Exception as e:
                _llm_latency_ms = round((time.time() - _llm_start) * 1000)
                logger.warning(
                    "Model node structured-output invocation failed — using fallback answer",
                    exc_info=True,
                    event_type="llm_invocation",
                    node_name="model_node",
                    phase="skill",
                    skill_id=skill_id,
                    latency_ms=_llm_latency_ms,
                    **error_log_fields(e, default_code=ErrorCode.LLM_INVOCATION_FAILED),
                )
                emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "model_node"})
                response = AIMessage(content=_NO_ANSWER_FALLBACK)
            else:
                # Fresh AIMessage (not the raw response as-is) — keeps
                # tool_calls empty regardless of provider quirks, and avoids
                # carrying provider-specific content blocks (e.g. Bedrock
                # adaptive-thinking's reasoning_content) into skill_messages.
                response = AIMessage(content=parsed.answer)
                response.usage_metadata = usage
                response.response_metadata = response_metadata
        _llm_latency_ms = round((time.time() - _llm_start) * 1000)

        # Extract token usage from response metadata (provider-dependent)
        usage = getattr(response, "usage_metadata", None) or {}
        input_tokens = usage.get("input_tokens") or usage.get("prompt_tokens")
        output_tokens = usage.get("output_tokens") or usage.get("completion_tokens")
        total_tokens = usage.get("total_tokens")
        model_id = getattr(response, "response_metadata", {}).get("model_id", "unknown")

        _tool_calls = response.tool_calls if hasattr(response, 'tool_calls') and response.tool_calls else []
        logger.info(
            "LLM response received",
            event_type="llm_invocation",
            node_name="model_node",
            phase="skill",
            skill_id=skill_id,
            iteration=iteration,
            latency_ms=_llm_latency_ms,
            model_id=model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            tool_calls=len(_tool_calls),
            tool_call_names=[tc["name"] for tc in _tool_calls] if _tool_calls else [],
        )
        #TODO - investigate model_id missing here
        emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds", dimensions={"model_id": model_id, "node_name": "model_node"})

        return {
            "skill_messages": [response],
            "iteration_count": iteration + 1,
        }
