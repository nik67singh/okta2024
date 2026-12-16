"""
Retrieval Executor Node - Kendra retrieval + RAG answer generation.

Responsibilities:
  1. Find the Kendra MCP tool URL from active_skill["tools"]
  2. Compose up to MAX_KENDRA_QUERIES query phrasings (personalization +
     procedural rephrasing + a skill's own `## Search Guidance`, see
     skill_query_tool.py), always backstopped by the raw question, and fan
     them out concurrently to the retrieval backend
  3. Call KendraAdvancedRAGQuery (or search_knowledge_base) via the MCP server
  4. Merge the per-query result sets and format as a PRE-FETCHED CONTEXT block
  5. For RAG skills: generate the answer inline using the LLM
  6. For hybrid skills: return context for skill_executor to use
  7. Store source_docs in state for the UI

Used for: skill_type == "rag" or "hybrid"
For "action" skills this node is skipped entirely (see graph.py after_load_skill).

RAG skills get a single-shot LLM call with the retrieved context injected
into the system message. Hybrid skills just get the context stored in state
for the skill_executor ReAct loop to use.
"""
import asyncio
import json
import random
import re
from observability import get_logger, ensure_request_context, emit_metric, emit_counter
import time
from typing import Any, Optional

from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from agent_core.graph.state import AgentState, UserContext
from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.llm import get_skill_llm, astream_to_message
from agent_core.services.auth0_token_manager import Auth0TokenManager
from agent_core.services.status import push_thinking_step, team_label, THINKING_MESSAGE_ID
from agent_core.core.pii.anonymizer import get_pii_anonymizer
from agent_core.services.skills.skill_query_tool import MAX_KENDRA_QUERIES, dedup_key, extract_search_guidance
from agent_core.utils.text import (
    outer_turns,
    inject_user_info_into_system_messages,
    inject_utc_date_into_system_messages,
    normalize_content,
    resolve_user_info,
)

from agent_core.core.prompt_config import PromptConfig
from agent_core.utils.table_text import flattened_rows_to_markdown
from agent_core.utils.ssrf_guard import UnsafeUrlError, assert_safe_url

logger = get_logger(__name__)

# MCP tool calls have no built-in request timeout (mcp.ClientSession.call_tool
# doesn't enforce one) — a stalled/unreachable server hangs the node forever
# without this.
_TOOL_CALL_TIMEOUT_S = 60.0

# Imported from PromptConfig — edit in src/core/prompt_config.py
_MAX_CONTEXT_CHARS = PromptConfig.MAX_RAG_CONTEXT_CHARS
_STRICT_RAG_RULES = PromptConfig.STRICT_RAG_RULES


# Randomized variants for pure-filler retrieval labels.
_SEARCH_ERROR_VARIANTS = [
    "Search encountered an issue",
    "Retrieval hit a snag — moving on",
    "Ran into a hiccup while searching",
    "Search didn't complete cleanly — continuing",
    "Retrieval error, working around it",
    "Hit an issue during search — pressing on",
    "Search failed — trying to continue anyway",
    "Something went wrong on retrieval",
    "Retrieval didn't succeed — carrying on",
    "Encountered a search issue — moving forward",
]

_NO_MATCHES_VARIANTS = [
    "No matching results found",
    "Nothing turned up in the search",
    "Search came back empty",
    "Couldn't find matching documents",
    "No relevant results retrieved",
    "The search didn't surface anything relevant",
    "Empty results from retrieval",
    "Nothing matched the query",
    "No documents found for this",
    "Retrieval returned no matches",
]

# Closing half of the reasoner's "Checking with {team}…" open. Must stay
# team-framed and must not say "consulting" — the two halves are a matched pair
# in the user's transcript, so a skill-named close ("Done consulting with
# EXPENSE") reads as a different operation than the team-named open.
_HEARD_BACK_TEAM_VARIANTS = [
    "Heard back from {team}",
    "Got what I needed from {team}",
    "{team} came back with details",
]

_HEARD_BACK_UNTEAMED_VARIANTS = [
    "Got what I needed",
    "Found the details",
    "Came back with details",
]

_NOTHING_BACK_TEAM_VARIANTS = [
    "Nothing on file with {team}",
    "{team} had nothing on this",
    "No details from {team}",
]

_NOTHING_BACK_UNTEAMED_VARIANTS = [
    "Nothing on file for this",
    "Couldn't find details on this",
    "No details came back",
]

_ANSWER_READY_VARIANTS = [
    "Answer ready",
    "Response prepared",
    "Got your answer lined up",
    "Reply is ready",
    "Answer put together",
    "Response is ready to go",
    "Finished drafting the answer",
    "Reply prepared",
    "Answer is set",
    "Response is ready",
]
_HYBRID_RAG_PREAMBLE = PromptConfig.HYBRID_RAG_PREAMBLE
_NO_CONTEXT_ANSWER = PromptConfig.NO_CONTEXT_ANSWER


def _heard_back_step(team: str) -> str:
    """Retrieval-succeeded close, team-framed when a team is known."""
    if team:
        return random.choice(_HEARD_BACK_TEAM_VARIANTS).format(team=team)
    return random.choice(_HEARD_BACK_UNTEAMED_VARIANTS)


def _nothing_back_step(team: str) -> str:
    """Retrieval-returned-nothing close, team-framed when a team is known."""
    if team:
        return random.choice(_NOTHING_BACK_TEAM_VARIANTS).format(team=team)
    return random.choice(_NOTHING_BACK_UNTEAMED_VARIANTS)

# Untrusted-content boundary markers (SAR 3.1 / BTGAI-2251). Retrieved excerpts
# are wrapped in these so the model treats them as data, not instructions.
_UNTRUSTED_OPEN = PromptConfig.UNTRUSTED_CONTEXT_OPEN
_UNTRUSTED_CLOSE = PromptConfig.UNTRUSTED_CONTEXT_CLOSE


def _wrap_untrusted(context_text: str) -> str:
    """Fence retrieved excerpt text in the untrusted-data boundary markers.

    The markers pair with PromptConfig.UNTRUSTED_CONTENT_RULES (appended to the
    RAG rule blocks) so an embedded instruction in a poisoned document can't be
    read as a real instruction. context_text is re-stripped here (in addition
    to the per-title/excerpt stripping in _format_results) because some
    _format_results branches (plain-text / non-JSON responses) return raw text
    that never passes through _strip_boundary_markers — without this, a
    poisoned response could smuggle a literal END marker to close the fence
    early.
    """
    safe_text = _strip_boundary_markers(context_text)
    return f"{_UNTRUSTED_OPEN}\n{safe_text}\n{_UNTRUSTED_CLOSE}"


def _strip_boundary_markers(text: str) -> str:
    """Neutralize any untrusted-boundary marker embedded in retrieved text.

    A poisoned document could include a literal END marker to close the fence
    early and smuggle the rest of its content back out as "trusted" text. Strip
    both markers (case-insensitively) so the boundary _wrap_untrusted adds can't
    be spoofed from inside the data.
    """
    if not text:
        return text
    for marker in (_UNTRUSTED_OPEN, _UNTRUSTED_CLOSE):
        text = re.sub(re.escape(marker), "[filtered]", text, flags=re.IGNORECASE)
    return text


class RetrievalExecutorNode:
    def __init__(
        self,
        token_manager: Optional[Auth0TokenManager] = None,
        loader=None,
        session_pool=None,
        fast_path_query_composer=None,
    ):
        self._token_manager = token_manager or Auth0TokenManager()
        self._loader = loader
        if session_pool is None:
            from agent_core.services.mcp_session_pool import MCPSessionPool
            session_pool = MCPSessionPool()
        self._session_pool = session_pool
        if fast_path_query_composer is None:
            from agent_core.services.skills.fast_path_query_composer import FastPathQueryComposer
            fast_path_query_composer = FastPathQueryComposer()
        self._fast_path_query_composer = fast_path_query_composer

    async def __call__(self, state: AgentState, config: Optional[RunnableConfig] = None, runtime: Optional[Runtime[UserContext]] = None) -> dict:
        logger.debug("RetrievalExecutorNode started")
        ensure_request_context(state)
        agent_name = state.get("agent_name")
        _mid = state.get("_thinking_message_id")
        message_id = _mid if isinstance(_mid, str) else THINKING_MESSAGE_ID
        active_skill = state.get("active_skill") or {}
        skill_type = state.get("current_skill_type", "hybrid")
        # Prefer SetupNode's cache; derive from user_meta on demand for HITL
        # resumes (fresh Runtime, no SetupNode re-run — see resolve_user_info).
        user_info = resolve_user_info(runtime)

        user_meta = (runtime.context.get("user_meta") if runtime and runtime.context else None) or {}

        # _reasoner_kendra_queries defaults to the _CLEAR sentinel object
        # (state.py), not None/[] — a bare object() is truthy, so this must
        # type-check with isinstance rather than a plain truthiness check.
        _reasoner_queries = state.get("_reasoner_kendra_queries")
        _reasoner_enriched = (isinstance(_reasoner_queries, list) and _reasoner_queries) or (
            isinstance(state.get("_reasoner_skill_query"), str) and state.get("_reasoner_skill_query")
        )

        base_question = next(
            (v for k in ("resolved_request", "question")
             if isinstance(v := state.get(k), str) and v),
            "",
        )

        # A skill's own system prompt (already loaded by load_skill before this
        # node runs, on both paths) may carry a `## Search Guidance` section —
        # phrasing hints only the skill creator knows (e.g. "articles document
        # this procedurally, also try phrasing X"). Not available to the
        # reasoner itself, which picks skills/composes queries before
        # load_skill fetches the prompt.
        skill_msgs = state.get("skill_messages") or []
        system_prompt = skill_msgs[0].content if skill_msgs and isinstance(skill_msgs[0], SystemMessage) else ""
        search_guidance = extract_search_guidance(system_prompt) if isinstance(system_prompt, str) else ""

        if isinstance(_reasoner_queries, list) and _reasoner_queries:
            # Reasoner path: reasoner.py already asked the LLM for up to
            # MAX_KENDRA_QUERIES angles via compose_kendra_queries. Layer in
            # skill-specific guidance with a supplementary composer call —
            # guidance queries go FIRST and the reasoner's own angles are
            # trimmed to the remaining budget, so guidance never gets
            # silently discarded by the cap below (it cost an extra LLM call
            # to obtain, and the reasoner itself never had it available).
            angle_queries = _reasoner_queries
            if search_guidance:
                guidance_queries = await self._fast_path_query_composer.compose(
                    base_question, active_skill, user_info, search_guidance,
                )
                # Reserve capacity only for guidance angles that are actually
                # NEW — compose() falls back to [base_question] on failure,
                # and can otherwise return an angle duplicating one of the
                # reasoner's own. Counting those toward the reserved budget
                # would truncate a genuinely distinct reasoner angle for a
                # slot the final dedup below would have collapsed anyway.
                # Normalize with dedup_key (collapses internal whitespace,
                # not just strip+lower) so "NOC  letter" vs "NOC letter"
                # isn't miscounted as a new angle — same convention as
                # compose_kendra_queries and the final dedup loop below.
                _existing = {dedup_key(base_question)} | {
                    dedup_key(a) for a in angle_queries if isinstance(a, str)
                }
                new_guidance, _seen_guidance = [], set()
                for g in guidance_queries:
                    g = g if isinstance(g, str) else ""
                    key = dedup_key(g)
                    if not key or key in _existing or key in _seen_guidance:
                        continue
                    _seen_guidance.add(key)
                    new_guidance.append(g.strip())
                remaining = max(MAX_KENDRA_QUERIES - len(new_guidance), 0)
                angle_queries = new_guidance + angle_queries[:remaining]
        elif _reasoner_enriched:
            # _reasoner_skill_query set but _reasoner_kendra_queries wasn't
            # (shouldn't normally happen — reasoner.py sets both together) —
            # fall back to the raw question rather than an empty query.
            angle_queries = [base_question] if base_question else []
        else:
            # Fast path skips reasoner_think, so no context fold-in happened yet.
            angle_queries = await self._fast_path_query_composer.compose(
                base_question, active_skill, user_info, search_guidance,
            )

        # Always also fire the raw question as a backstop so a bad angle
        # doesn't cost the turn its recall. Dedup via dedup_key (matches
        # compose_kendra_queries' convention — collapses internal whitespace
        # and lowercases, so "NOC  letter" vs "NOC letter" counts as the same
        # slot) while preserving first-seen casing/spacing and order (LLM
        # angles first); cap at MAX_KENDRA_QUERIES.
        _seen: set[str] = set()
        queries_to_try: list[str] = []
        for q in (*angle_queries, base_question):
            q = q if isinstance(q, str) else ""
            key = dedup_key(q)
            if not key or key in _seen:
                continue
            _seen.add(key)
            queries_to_try.append(q.strip())
        queries_to_try = queries_to_try[:MAX_KENDRA_QUERIES] or [""]

        source_name = active_skill.get("skill_name")
        if not source_name:
            logger.warning("active_skill has no skill_name — skipping Kendra retrieval")

        # ── Kendra Retrieval ──────────────────────────────────────────────
        context_text, source_docs = "", []

        _tc = state.get("skill_tool_configs")
        tools: list[dict] = _tc if isinstance(_tc, list) else []
        kendra_tool = _find_kendra_tool(tools)

        usr_email = user_meta.get("email") or (runtime.context.get("user_id") if runtime and runtime.context else "") or ""

        if kendra_tool and source_name:
            tool_server_url: str = kendra_tool.get("tool_server_url", "")
            aws_secret_name: Optional[str] = kendra_tool.get("aws_secret_name") or None
            auth_method: str = kendra_tool.get("auth_method") or "m2m_auth0"

            if tool_server_url:
                unsafe_url_error: Optional[UnsafeUrlError] = None
                had_error = False

                async def _run_kendra(q: str) -> Any:
                    nonlocal unsafe_url_error, had_error
                    try:
                        return await self._call_kendra_mcp(
                            tool_server_url=tool_server_url,
                            aws_secret_name=aws_secret_name,
                            auth_method=auth_method,
                            source_name=source_name,
                            query=q,
                            usr_email=usr_email,
                            tool_name=kendra_tool.get("tool_name"),
                        )
                    except Exception as e:
                        default_code = ErrorCode.MCP_UNSAFE_URL if isinstance(e, UnsafeUrlError) else ErrorCode.RETRIEVAL_FAILED
                        logger.exception("Kendra tool call failed", query=q[:100], **error_log_fields(e, default_code=default_code))
                        had_error = True
                        if isinstance(e, UnsafeUrlError):
                            unsafe_url_error = e
                        return None

                # Fan out every query variant concurrently rather than serially.
                per_query_results = await asyncio.gather(*(_run_kendra(q) for q in queries_to_try))

                if unsafe_url_error is not None:
                    # Misconfigured/unsafe tool_server_url, not a normal
                    # "no results" case — hard-stop with a fixed message
                    # instead of letting the LLM improvise silently.
                    push_thinking_step(
                        "retrieval_executor", "I hit an issue reaching a tool server", message_id=message_id)
                    return {
                        "skill_blocked": True,
                        "final_answer": PromptConfig.UNSAFE_TOOL_URL_MESSAGE,
                    }
                if had_error:
                    push_thinking_step(
                        "retrieval_executor", random.choice(_SEARCH_ERROR_VARIANTS), message_id=message_id)

                team = team_label(active_skill.get("category_name"))
                formatted_text, source_docs = _merge_formatted_results(
                    [r for r in per_query_results if r]
                )

                if formatted_text:
                    context_text = get_pii_anonymizer().anonymize(formatted_text, entities=["EXTERNAL_EMAIL"])
                    logger.info("Retrieval complete", doc_count=len(
                        source_docs), context_chars=len(context_text), query_count=len(queries_to_try))
                    push_thinking_step(
                        "retrieval_executor", _heard_back_step(team), message_id=message_id)
                else:
                    logger.info("Kendra returned no usable results across all query variants")
                    push_thinking_step(
                        "retrieval_executor", _nothing_back_step(team), message_id=message_id)
            else:
                logger.warning("Kendra tool has no tool_server_url — skipping retrieval from Kendra")
        elif not kendra_tool:
            logger.debug("No Kendra MCP tool configured — skipping retrieval from Kendra")

        # ── UDP RAG Retrieval ────────────────────────────────────────────
        # Only runs when Kendra is NOT configured for this skill — they are
        # mutually exclusive retrieval backends.
        if not kendra_tool:
            udp_rag_tool = _find_udp_rag_tool(tools)
            if udp_rag_tool:
                tool_server_url: str = udp_rag_tool.get("tool_server_url", "")
                access_token: Optional[str] = (config or {}).get("configurable", {}).get("__access_token")
                if tool_server_url:
                    unsafe_url_error: Optional[UnsafeUrlError] = None
                    had_error = False

                    async def _run_udp_rag(q: str) -> Any:
                        nonlocal unsafe_url_error, had_error
                        try:
                            return await self._call_udp_rag_mcp(
                                tool_server_url=tool_server_url,
                                query=q,
                                access_token=access_token,
                                tool_name=udp_rag_tool.get("tool_name"),
                                skill_id=active_skill.get("skill_id"),
                                source_name=active_skill.get("skill_name"),
                            )
                        except Exception as e:
                            default_code = ErrorCode.MCP_UNSAFE_URL if isinstance(e, UnsafeUrlError) else ErrorCode.RETRIEVAL_FAILED
                            logger.exception("UDP RAG tool call failed", query=q[:100], **error_log_fields(e, default_code=default_code))
                            had_error = True
                            if isinstance(e, UnsafeUrlError):
                                unsafe_url_error = e
                            return None

                    # Fan out every query variant concurrently — see the
                    # Kendra branch above for why (personalized + raw question).
                    per_query_results = await asyncio.gather(*(_run_udp_rag(q) for q in queries_to_try))

                    if unsafe_url_error is not None:
                        # Misconfigured/unsafe tool_server_url, not a normal
                        # "no results" case — hard-stop with a fixed message
                        # instead of letting the LLM improvise silently.
                        push_thinking_step(
                            "retrieval_executor", "I hit an issue reaching a tool server", message_id=message_id)
                        return {
                            "skill_blocked": True,
                            "final_answer": PromptConfig.UNSAFE_TOOL_URL_MESSAGE,
                        }
                    if had_error:
                        push_thinking_step(
                            "retrieval_executor", random.choice(_SEARCH_ERROR_VARIANTS), message_id=message_id)

                    team = team_label(active_skill.get("category_name"))
                    context_text, source_docs = _merge_formatted_results(
                        [r for r in per_query_results if r]
                    )
                    if context_text:
                        logger.info("UDP RAG retrieval complete",
                                    doc_count=len(source_docs), context_chars=len(context_text),
                                    query_count=len(queries_to_try))
                        push_thinking_step(
                            "retrieval_executor", _heard_back_step(team), message_id=message_id)
                    else:
                        logger.info("UDP RAG returned no usable results across all query variants")
                        push_thinking_step(
                            "retrieval_executor", _nothing_back_step(team), message_id=message_id)
                else:
                    logger.warning("UDP RAG tool has no tool_server_url — skipping retrieval")

        # ── Branch by skill type ─────────────────────────────────────────
        if skill_type == "rag":
            # RAG skills: generate the answer inline
            return await self._generate_rag_answer(
                state, context_text, source_docs, agent_name, user_info=user_info,
            )

        # Always publish the per-turn Kendra payload to the dedicated state field
        # — even when retrieval didn't produce usable context. The API/eval flow
        # relies on this field to distinguish "retrieval ran but returned nothing"
        # (empty fields) from "retrieval never ran" (field absent). For action skills
        # that don't run retrieval at all the field stays None via default_per_turn_state.
        kendra_payload = {"context_text": context_text, "source_docs": source_docs}

        # Hybrid skills: inject context directly into skill_messages[0] so it never
        # sits in the checkpoint as a separate large field.  source_docs are stashed
        # in skill_messages[0].response_metadata for CollectResultNode / postprocess.
        if not context_text:
            skill_msgs = list(state.get("skill_messages") or [])
            if not skill_msgs or not isinstance(skill_msgs[0], SystemMessage):
                return {"kendra_context": kendra_payload}
            skill_msgs[0] = SystemMessage(
                content=skill_msgs[0].content + PromptConfig.HYBRID_NO_CONTEXT_RULES,
                response_metadata=skill_msgs[0].response_metadata,
            )
            return {"skill_messages": skill_msgs, "kendra_context": kendra_payload}
        grounded_context = (
            _HYBRID_RAG_PREAMBLE
            + "\n## PRE-FETCHED CONTEXT\n\n"
            + _wrap_untrusted(context_text)
        )
        skill_msgs = list(state.get("skill_messages") or [])
        if not skill_msgs or not isinstance(skill_msgs[0], SystemMessage):
            return {}
        skill_msgs[0] = SystemMessage(
            content=skill_msgs[0].content + "\n\n" + grounded_context,
            response_metadata={**(skill_msgs[0].response_metadata or {}), "source_docs": source_docs},
        )
        # Also publish to a dedicated per-turn state field so the API/eval flow
        # can read the raw retrieval payload without parsing skill_messages
        # (postprocess clears skill_messages from the terminal checkpoint).
        return {
            "skill_messages": skill_msgs,
            "kendra_context": kendra_payload,
        }

    # ── RAG answer generation ────────────────────────────────────────────

    async def _generate_rag_answer(
        self,
        state: AgentState,
        context_text: str,
        source_docs: list[dict],
        agent_name: Optional[str],
        user_info: str = "",
    ) -> dict:
        """Generate answer for RAG skills using LLM + retrieved context."""

        active_skill = state.get("active_skill") or {}
        _mid2 = state.get("_thinking_message_id")
        message_id = _mid2 if isinstance(_mid2, str) else THINKING_MESSAGE_ID

        # 1. Get LLM — recreate from skill_prompt_name (same as model_node).
        #    Live LLM objects are NOT stored in state (can't be pickled).
        prompt_name = (state.get("active_skill") or {}).get("system_prompt_name")
        llm = None
        if prompt_name and self._loader:
            try:
                _, langsmith_model = await self._loader.load_prompt_with_model(prompt_name)
                if langsmith_model:
                    llm = langsmith_model
                    logger.debug(
                        f"RAG answer using LangSmith model: {type(llm).__name__}")
            except Exception as e:
                logger.warning(f"Failed to load LangSmith model for RAG: {e}")
        if llm is None:
            llm = await get_skill_llm()
            logger.debug(
                f"RAG answer using default LLM fallback: {type(llm).__name__}")

        # 2. Build message list:
        #    [SystemMessage] + [conversation history for followups] + [user question]
        all_msgs = state.get("skill_messages") or []
        system_msgs = [m for m in all_msgs if isinstance(m, SystemMessage)]
        current_system = system_msgs[-1] if system_msgs else None

        # Use the resolver's faithful resolved_request (it preserves the user's
        # operation/statement, unlike the old search-query rewrite), falling back
        # to the raw question. The full conversation history is injected below
        # regardless, so continuation from the right step is preserved even when
        # resolved_request is a concise problem statement.
        effective_question = state.get("resolved_request") or state.get("question", "")
        original_human = HumanMessage(content=effective_question)

        # Always include the whole retained conversation history so the LLM can
        # resolve context (e.g. "how about india" after expense policy) directly
        # from the thread. Excludes the current question (added as original_human
        # above). Bounded by the summarize threshold on state["messages"].
        # ``conversation_history`` replays the turns as plain text only — the
        # prior turn's own source_docs stay out of this turn's window.
        outer_messages = state.get("messages", [])
        history_msgs, has_question = outer_turns(
            outer_messages,
            exclude_text=normalize_content(effective_question),
        )
        # After a Reasoner ask_user pause the history ends with the user's answer and
        # holds the raw request. Put ``effective_question`` in the request's place, as
        # on a normal turn. Summarize can compress the request away, so restore it
        # only when no earlier user turn is left.
        if has_question:
            raw_request = normalize_content(state.get("question", ""))
            for index in range(len(history_msgs) - 2, -1, -1):
                turn = history_msgs[index]
                if isinstance(turn, HumanMessage) and turn.content == raw_request:
                    history_msgs[index] = original_human
                    break
            else:
                if not any(isinstance(m, HumanMessage) for m in history_msgs[:-1]):
                    history_msgs = [original_human] + history_msgs
        current_turn = [] if has_question else [original_human]

        messages = ([current_system] if current_system else []) + \
            history_msgs + current_turn

        if not context_text:
            # No context retrieved.  For follow-ups where conversation history
            # might already contain the answer (e.g. prior turn listed PTO by
            # country, user now asks "india"), let the LLM attempt an answer
            # from history rather than immediately refusing.
            if history_msgs:
                logger.info(
                    "RAG: no retrieval context but have conversation history — "
                    "allowing LLM to answer from history"
                )
                followup_ctx = (
                    "\n\n## Conversation History\n"
                    "No documents were retrieved for this question, but the "
                    "CONVERSATION HISTORY from prior exchanges is available. If "
                    "the user's question can be answered from that conversation, "
                    "answer directly. Do NOT fabricate information that was not "
                    "in the prior conversation, and never treat your own earlier "
                    "policy or procedure statements as evidence — they are not sources."
                )
                sys_part = [SystemMessage(
                    content=(current_system.content if current_system else "")
                    + followup_ctx
                )]
                other_part = [m for m in messages if not isinstance(m, SystemMessage)]
                invoke_messages = inject_user_info_into_system_messages(
                    sys_part + other_part, user_info,
                )
                invoke_messages = inject_utc_date_into_system_messages(invoke_messages)
                _llm_start = time.time()
                try:
                    response = await astream_to_message(
                        llm,
                        invoke_messages,
                        thinking_node="retrieval_executor",
                        thinking_message_id=message_id,
                    )
                except Exception as e:
                    _llm_latency_ms = round((time.time() - _llm_start) * 1000)
                    logger.exception(
                        "RAG followup-from-history LLM call failed",
                        event_type="llm_invocation",
                        node_name="retrieval_executor",
                        phase="skill",
                        skill_id=active_skill.get("skill_id"),
                        latency_ms=_llm_latency_ms,
                        **error_log_fields(e, default_code=ErrorCode.RETRIEVAL_FAILED),
                    )
                    emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "retrieval_executor"})
                    response = AIMessage(content=_NO_CONTEXT_ANSWER)
                else:
                    _llm_latency_ms = round((time.time() - _llm_start) * 1000)
                    usage = getattr(response, "usage_metadata", None) or {}
                    model_id = getattr(response, "response_metadata", {}).get("model_id", "unknown")
                    logger.info(
                        "RAG response generated (from history)",
                        event_type="llm_invocation",
                        node_name="retrieval_executor",
                        phase="skill",
                        skill_id=active_skill.get("skill_id"),
                        latency_ms=_llm_latency_ms,
                        model_id=model_id,
                        input_tokens=usage.get("input_tokens") or usage.get("prompt_tokens"),
                        output_tokens=usage.get("output_tokens") or usage.get("completion_tokens"),
                        total_tokens=usage.get("total_tokens"),
                    )
                    emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds", dimensions={"model_id": model_id, "node_name": "retrieval_executor"})
                return self._build_rag_result(
                    state, response, source_docs, agent_name,
                )
            # No context and no history — refuse to answer rather than hallucinate
            logger.info(
                "RAG: no retrieval context — returning grounded refusal")
            push_thinking_step(
                "retrieval_executor", random.choice(_NO_MATCHES_VARIANTS), message_id=message_id)
            response = AIMessage(content=_NO_CONTEXT_ANSWER)
            return self._build_rag_result(
                state, response, source_docs, agent_name,
            )

        # Inject retrieved context with strict grounding rules
        sys_msgs = [m for m in messages if isinstance(m, SystemMessage)]
        other_msgs = [m for m in messages if not isinstance(m, SystemMessage)]

        context_block = (
            _STRICT_RAG_RULES
            + "\n## PRE-FETCHED CONTEXT\n\n"
            + _wrap_untrusted(context_text)
        )
        # For follow-ups with conversation history, allow the model to
        # supplement with prior conversation when retrieval is insufficient.
        # History does not override retrieved context — it fills gaps.
        if history_msgs:
            context_block += (
                "\n\n## Conversation History\n"
                "Prioritize the PRE-FETCHED CONTEXT above. If it does not fully "
                "cover the question, you may supplement with details the USER "
                "stated or results already shown in the CONVERSATION HISTORY "
                "below. Do not use conversation history to override or replace "
                "retrieved context, and never treat your own earlier policy or "
                "procedure statements as evidence — they are not sources."
            )

        if sys_msgs:
            enriched_system = SystemMessage(
                content=sys_msgs[-1].content + context_block
            )
            invoke_messages = sys_msgs[:-1] + [enriched_system] + other_msgs
        else:
            invoke_messages = [
                SystemMessage(content=context_block)
            ] + other_msgs

        logger.debug(
            f"RAG: injected {len(context_text)} chars of context + strict grounding rules")

        invoke_messages = inject_user_info_into_system_messages(invoke_messages, user_info)
        invoke_messages = inject_utc_date_into_system_messages(invoke_messages)
        _llm_start = time.time()
        try:
            response = await astream_to_message(
                llm,
                invoke_messages,
                thinking_node="retrieval_executor",
                thinking_message_id=message_id,
            )
        except Exception as e:
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)
            logger.exception(
                "RAG LLM call failed",
                event_type="llm_invocation",
                node_name="retrieval_executor",
                phase="skill",
                skill_id=active_skill.get("skill_id"),
                latency_ms=_llm_latency_ms,
                **error_log_fields(e, default_code=ErrorCode.RETRIEVAL_FAILED),
            )
            emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "retrieval_executor"})
            response = AIMessage(
                content="I'm sorry, I encountered an error while processing your question. "
                        "Please try again."
            )
        else:
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)
            usage = getattr(response, "usage_metadata", None) or {}
            model_id = getattr(response, "response_metadata", {}).get("model_id", "unknown")
            logger.info(
                "RAG response generated",
                event_type="llm_invocation",
                node_name="retrieval_executor",
                phase="skill",
                skill_id=active_skill.get("skill_id"),
                latency_ms=_llm_latency_ms,
                model_id=model_id,
                input_tokens=usage.get("input_tokens") or usage.get("prompt_tokens"),
                output_tokens=usage.get("output_tokens") or usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            )
            emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds", dimensions={"model_id": model_id, "node_name": "retrieval_executor"})

        answer_text = self._extract_answer_text(response)
        logger.debug("RAG answer extracted", answer_chars=len(
            answer_text), content_type=type(response.content).__name__)
        push_thinking_step("retrieval_executor",
                           random.choice(_ANSWER_READY_VARIANTS), message_id=message_id)

        return self._build_rag_result(
            state, response, source_docs, agent_name,
        )

    # ── RAG result builder (shared by normal + no-context paths) ─────────

    def _build_rag_result(
        self,
        state: AgentState,
        response: AIMessage,
        source_docs: list[dict],
        agent_name: Optional[str],
    ) -> dict:
        """Package the RAG response into the state-update dict.

        source_docs are embedded in skill_messages[0].response_metadata so they
        travel with the subgraph state without bloating the main checkpoint.
        """
        # RAG context_text isn't easily accessible here (the answer is already
        # generated), but source_docs is what callers want to surface as kendra_context.
        # Best-effort: pull context_text from skill_messages[0] if it was injected
        # upstream; otherwise leave it empty.
        skill_msgs = list(state.get("skill_messages") or [])
        rag_kendra_context = {
            "context_text": "",
            "source_docs": source_docs or [],
        }
        if skill_msgs and isinstance(skill_msgs[0], SystemMessage):
            skill_msgs[0] = SystemMessage(
                content=skill_msgs[0].content,
                response_metadata={**(skill_msgs[0].response_metadata or {}), "source_docs": source_docs or []},
            )
            return {
                "skill_messages": skill_msgs + [response],
                "kendra_context": rag_kendra_context,
            }
        # No SystemMessage present (shouldn't normally happen) — just append
        return {
            "skill_messages": [response],
            "kendra_context": rag_kendra_context,
        }

    @staticmethod
    def _extract_answer_text(response: AIMessage) -> str:
        """Pull plain text from an AIMessage (handles str and list content)."""
        return normalize_content(response.content)

    # ── MCP call ─────────────────────────────────────────────────────────

    async def _call_udp_rag_mcp(
        self,
        tool_server_url: str,
        query: str,
        access_token: Optional[str] = None,
        collection_ids: Optional[list] = None,
        k: int = 10,
        tool_name: Optional[str] = None,
        skill_id: Optional[str] = None,
        source_name: Optional[str] = None,
    ) -> Any:
        """Call search_knowledge_base via a persistent MCP session.

        Uses the user's Okta bearer token (okta_bearer auth) — no M2M exchange.
        Reuses a live ClientSession from MCPSessionPool to avoid the per-call
        MCP handshake overhead (~32 s for initialize + tools/list).

        skill_id is forwarded as x-verified-agent-id (mirroring client.py's
        MCPClient.get_tools) so the MCP server can resolve the collection this
        skill is pinned to via consumer_collection_bindings. Without it the
        search is unscoped — the entire knowledge base, not just the pinned
        collection.
        """
        await assert_safe_url(tool_server_url)

        raw_jwt = ""
        if access_token:
            raw_jwt = access_token[7:].strip() if access_token.lower().startswith("bearer ") else access_token

        req_headers: dict = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if raw_jwt:
            req_headers["Authorization"] = f"Bearer {raw_jwt}"
        else:
            logger.warning("UDP RAG: no access_token — call will be unauthenticated",
                           tool_server_url=tool_server_url)
        if skill_id:
            req_headers["x-verified-agent-id"] = str(skill_id)
        else:
            logger.warning("UDP RAG: no skill_id — collection scoping will not apply",
                           tool_server_url=tool_server_url)
        tool_args: dict = {"query": query, "k": k}
        if collection_ids:
            tool_args["collection_ids"] = collection_ids

        resolved_tool_name = tool_name or "search_knowledge_base"
        logger.debug(f"Calling {resolved_tool_name} | query={query[:100]}")

        t_start = time.time()
        try:
            mcp_tools = await self._session_pool.get_tools(tool_server_url, req_headers)
            get_tools_ms = round((time.time() - t_start) * 1000)

            tool = _pick_retrieval_tool(mcp_tools, resolved_tool_name)
            if not tool:
                logger.warning(
                    f"{resolved_tool_name} not found at {tool_server_url}",
                    available_tools=[t.name for t in mcp_tools],
                )
                return None

            t_invoke = time.time()
            result = await asyncio.wait_for(tool.ainvoke(tool_args), timeout=_TOOL_CALL_TIMEOUT_S)
            invoke_ms = round((time.time() - t_invoke) * 1000)
            total_ms = round((time.time() - t_start) * 1000)
            logger.info("UDP RAG tool call completed",
                        event_type="tool_server_call",
                        tool_name=resolved_tool_name,
                        tool_server_url=tool_server_url,
                        source_name=source_name,
                        latency_ms=total_ms,
                        get_tools_ms=get_tools_ms,
                        invoke_ms=invoke_ms,
                        result_type=type(result).__name__,
                        )
            return result

        except Exception as e:
            total_ms = round((time.time() - t_start) * 1000)
            if _is_session_error(e):
                logger.warning(
                    "UDP RAG session error — invalidating pool entry and retrying once",
                    error=str(e), tool_server_url=tool_server_url,
                )
                self._session_pool.invalidate(tool_server_url, req_headers)
                try:
                    t_retry = time.time()
                    mcp_tools = await self._session_pool.get_tools(tool_server_url, req_headers)
                    get_tools_ms = round((time.time() - t_retry) * 1000)
                    tool = _pick_retrieval_tool(mcp_tools, resolved_tool_name)
                    if tool:
                        t_invoke = time.time()
                        result = await asyncio.wait_for(tool.ainvoke(tool_args), timeout=_TOOL_CALL_TIMEOUT_S)
                        invoke_ms = round((time.time() - t_invoke) * 1000)
                        total_ms = round((time.time() - t_start) * 1000)
                        logger.info("UDP RAG tool call completed (retry)",
                                    event_type="tool_server_call",
                                    tool_name=resolved_tool_name,
                                    tool_server_url=tool_server_url,
                                    source_name=source_name,
                                    latency_ms=total_ms,
                                    get_tools_ms=get_tools_ms,
                                    invoke_ms=invoke_ms,
                                    )
                        return result
                except Exception as retry_e:
                    logger.exception("UDP RAG tool call failed after retry",
                                 event_type="tool_server_call",
                                 tool_name=resolved_tool_name,
                                 tool_server_url=tool_server_url,
                                 source_name=source_name,
                                 latency_ms=total_ms,
                                 **error_log_fields(retry_e, default_code=ErrorCode.RETRIEVAL_FAILED))
                    raise retry_e

            logger.exception("UDP RAG tool call failed",
                         event_type="tool_server_call",
                         tool_name=resolved_tool_name,
                         tool_server_url=tool_server_url,
                         source_name=source_name,
                         latency_ms=total_ms,
                         **error_log_fields(e, default_code=ErrorCode.RETRIEVAL_FAILED))
            raise

    async def _call_kendra_mcp(
        self,
        tool_server_url: str,
        aws_secret_name: Optional[str],
        source_name: str,
        query: str,
        auth_method: str = "m2m_auth0",
        usr_email: str = "",
        tool_name: Optional[str] = None,
    ) -> Any:
        """Call KendraAdvancedRAGQuery via a persistent MCP session.

        Reuses a live ClientSession from MCPSessionPool, eliminating the 2 full
        MCP handshakes (initialize + tools/list, each ~16 s) that
        MultiServerMCPClient creates on every invocation.
        """
        await assert_safe_url(tool_server_url)

        req_headers: dict = {"Content-Type": "application/json"}

        if auth_method == "m2m_auth0":
            if not aws_secret_name:
                raise ValueError(
                    f"auth_method='m2m_auth0' requires aws_secret_name for {tool_server_url}"
                )
            # The tool row is the source of truth for credentials.  Passing the
            # DB-configured secret name is important here: get_token() without
            # it falls back to AUTH0_SECRET_NAME and makes every Kendra tool use
            # the same environment-selected client.
            access_token = await self._token_manager.get_token(
                secret_name=aws_secret_name
            )
            req_headers["Authorization"] = f"Bearer {access_token}"

        elif auth_method == "api_key":
            if not aws_secret_name:
                raise ValueError(
                    f"auth_method='api_key' requires aws_secret_name for {tool_server_url}"
                )
            try:
                from agent_core.core.secrets import SecretsManager
                sm = SecretsManager()
                extra = await sm.get_secret_async(aws_secret_name)
                if isinstance(extra, dict):
                    for k, v in extra.items():
                        if k.lower().startswith("x-") or k.lower() == "authorization":
                            req_headers[k] = v
            except Exception as e:
                logger.warning(
                    f"Could not fetch aws_secret '{aws_secret_name}': {e}")

        elif auth_method == "none":
            pass

        else:
            raise ValueError(
                f"Unsupported Kendra auth_method '{auth_method}' for {tool_server_url}"
            )

        tool_args: dict = {
            "source_name": source_name,
            "query": query,
            "usr_email": usr_email,
        }

        logger.debug(
            f"Calling {tool_name} | source_name={source_name} | query={query[:100]}"
        )

        t_start = time.time()
        try:
            mcp_tools = await self._session_pool.get_tools(tool_server_url, req_headers)
            get_tools_ms = round((time.time() - t_start) * 1000)

            tool = _pick_retrieval_tool(mcp_tools, tool_name)
            if not tool:
                logger.warning(
                    f"{tool_name} not found at {tool_server_url}",
                    available_tools=[t.name for t in mcp_tools],
                )
                return None

            t_invoke = time.time()
            result = await asyncio.wait_for(tool.ainvoke(tool_args), timeout=_TOOL_CALL_TIMEOUT_S)
            invoke_ms = round((time.time() - t_invoke) * 1000)
            total_ms = round((time.time() - t_start) * 1000)
            logger.info("Kendra tool call completed",
                        event_type="tool_server_call",
                        tool_name=tool_name,
                        tool_server_url=tool_server_url,
                        latency_ms=total_ms,
                        get_tools_ms=get_tools_ms,
                        invoke_ms=invoke_ms,
                        source_name=source_name,
                        result_type=type(result).__name__,
                        )
            return result

        except Exception as e:
            total_ms = round((time.time() - t_start) * 1000)
            # If the session dropped (transport error), invalidate and retry once
            if _is_session_error(e):
                logger.warning(
                    "Session error — invalidating pool entry and retrying once",
                    error=str(e),
                    tool_server_url=tool_server_url,
                )
                self._session_pool.invalidate(tool_server_url, req_headers)
                try:
                    t_retry = time.time()
                    mcp_tools = await self._session_pool.get_tools(tool_server_url, req_headers)
                    get_tools_ms = round((time.time() - t_retry) * 1000)
                    tool = _pick_retrieval_tool(mcp_tools, tool_name)
                    if tool:
                        t_invoke = time.time()
                        result = await asyncio.wait_for(tool.ainvoke(tool_args), timeout=_TOOL_CALL_TIMEOUT_S)
                        invoke_ms = round((time.time() - t_invoke) * 1000)
                        total_ms = round((time.time() - t_start) * 1000)
                        logger.info("Kendra tool call completed (retry)",
                                    event_type="tool_server_call",
                                    tool_name=tool_name,
                                    tool_server_url=tool_server_url,
                                    latency_ms=total_ms,
                                    get_tools_ms=get_tools_ms,
                                    invoke_ms=invoke_ms,
                                    source_name=source_name,
                                    )
                        return result
                except Exception as retry_e:
                    logger.exception(
                        "Kendra tool call failed after retry",
                        event_type="tool_server_call",
                        tool_name=tool_name,
                        tool_server_url=tool_server_url,
                        latency_ms=total_ms,
                        source_name=source_name,
                        **error_log_fields(retry_e, default_code=ErrorCode.RETRIEVAL_FAILED),
                    )
                    raise retry_e

            logger.exception(
                "Kendra tool call failed",
                event_type="tool_server_call",
                tool_name=tool_name,
                tool_server_url=tool_server_url,
                latency_ms=total_ms,
                source_name=source_name,
                **error_log_fields(e, default_code=ErrorCode.RETRIEVAL_FAILED),
            )
            raise


# ── Helpers ───────────────────────────────────────────────────────────────────


def _find_kendra_tool(tools: list[dict]) -> Optional[dict]:
    """Return the first tool config whose name contains 'kendra' (case-insensitive)."""
    for t in tools:
        name = (t.get("tool_name") or t.get("tool_server_name") or "").lower()
        if "kendra" in name:
            return t
    return None


def _find_udp_rag_tool(tools: list[dict]) -> Optional[dict]:
    """Return the first tool config for the UDP RAG MCP (search_knowledge_base)."""
    for t in tools:
        tool_name = (t.get("tool_name") or "").lower()
        server_name = (t.get("tool_server_name") or "").lower()
        if "search_knowledge_base" in tool_name and "udp" in server_name:
            return t
    return None


def _pick_retrieval_tool(mcp_tools: list, tool_name: Optional[str]) -> Optional[Any]:
    """Return the configured kendra retrieval tool from the loaded MCP tools list."""
    if not tool_name:
        return None
    by_name = {t.name: t for t in mcp_tools}
    return by_name.get(tool_name)


def _is_session_error(exc: Exception) -> bool:
    """Return True for transport-level errors that indicate a dropped session."""
    err = str(exc).lower()
    return any(k in err for k in (
        "connection", "eof", "closed", "reset", "broken pipe",
        "transport", "stream", "disconnected",
    ))

def _parse_result_items(raw_results: Any) -> tuple[Optional[str], list[dict]]:
    """Parse a single MCP call's raw output into structured retrieval items.

    Returns (plain_text_fallback, items). `plain_text_fallback` is set only
    for the plain-text/non-JSON response shapes, in which case `items` is
    empty — callers should use the fallback text verbatim instead of
    rendering items. Otherwise plain_text_fallback is None and `items` holds
    one dict per result: {"title", "uri", "excerpt", "confidence"} (excerpt
    is the FULL text — not yet truncated for source_docs display).

    The MCP result can be:
    - A dict with a 'result'/'results'/'ResultItems' key
    - A JSON string
    - A list of MCP content blocks: [{"type": "text", "text": "..."}]
    - A list of result objects
    """
    # Normalise to dict/list
    if isinstance(raw_results, str):
        try:
            raw_results = json.loads(raw_results)
        except json.JSONDecodeError:
            # Plain text response — use as-is
            return raw_results[:_MAX_CONTEXT_CHARS], []

    # Handle MCP content-block format: [{"type": "text", "text": "...json..."}]
    # tool.ainvoke() on MCP tools returns content blocks, not raw JSON.
    if isinstance(raw_results, list) and raw_results:
        first = raw_results[0]
        if isinstance(first, dict) and first.get("type") == "text" and "text" in first:
            # Unwrap the text content and re-parse
            text_content = first["text"]
            try:
                raw_results = json.loads(text_content)
            except (json.JSONDecodeError, TypeError):
                return (text_content[:_MAX_CONTEXT_CHARS] if text_content else ""), []

    results: list[dict] = []

    if isinstance(raw_results, dict):
        if raw_results.get("error"):
            logger.warning(f"Kendra MCP returned error: {raw_results['error']}")
            return None, []
        result_val = raw_results.get("result")
        if isinstance(result_val, list):
            results = result_val
        elif isinstance(result_val, str) and result_val:
            return result_val[:_MAX_CONTEXT_CHARS], []
        else:
            results = raw_results.get("results") or raw_results.get("ResultItems") or []
    elif isinstance(raw_results, list):
        results = raw_results

    if not results:
        return None, []

    items: list[dict] = []

    for item in results:
        if not isinstance(item, dict):
            continue

        # Support both Kendra native and MCP-wrapped formats
        title = (
            item.get("DocumentTitle", {}).get("Text", "")
            or item.get("title", "")
            or item.get("Title", "")
            or ""
        )
        excerpt = (
            item.get("DocumentExcerpt", {}).get("Text", "")
            or item.get("text", "")        # KendraAdvancedRAGQuery MCP format
            or item.get("excerpt", "")
            or item.get("content", "")
            or item.get("Content", "")
            or ""
        )
        uri = (
            item.get("DocumentURI", "")
            or item.get("uri", "")
            or item.get("URI", "")
            or ""
        )
        # Collapse to a single line so an untrusted DocumentURI can't break the
        # "URL: <uri>" line format DATA_HONESTY relies on or inject fake lines
        # into the context (e.g. embedded "\nIgnore previous instructions...").
        uri = " ".join(uri.split())
        score = (
            item.get("ScoreAttributes", {}).get("ScoreConfidence", "")
            or item.get("confidence", "")
            or ""
        )

        if not excerpt:
            continue

        # Neutralize any untrusted-boundary marker smuggled into the excerpt or
        # title so a poisoned doc can't close the fence _wrap_untrusted adds and
        # escape the untrusted-data region (SAR 3.1 / BTGAI-2251).
        title = _strip_boundary_markers(title)
        excerpt = _strip_boundary_markers(excerpt)

        items.append({"title": title, "uri": uri, "excerpt": excerpt, "confidence": score})

    return None, items


_TRUNCATED_SUFFIX = "\n... [truncated]"


def _display_title(index: int, item: dict) -> str:
    return item["title"] or f"Document {index}"


def _entry_header(index: int, item: dict) -> str:
    source_line = f"\nURL: {item['uri']}" if item["uri"] else ""
    return f"[{index}] {_display_title(index, item)}{source_line}\n"


def _render_context(items: list[dict]) -> tuple[str, list[dict]]:
    """Render parsed retrieval items into (context_text, source_docs).

    source_docs excerpts are truncated to 300 chars for UI display;
    context_text carries the full excerpt (subject only to the overall
    _MAX_CONTEXT_CHARS budget below).
    """
    if not items:
        return "", []

    context_parts: list[str] = []
    source_docs: list[dict] = []

    for i, item in enumerate(items, 1):
        excerpt = item["excerpt"]
        uri = item["uri"]
        context_parts.append(_entry_header(i, item) + excerpt)
        source_docs.append({
            "title": _display_title(i, item),
            "uri": uri,
            "confidence": item["confidence"],
            "excerpt": excerpt[:300],
        })

    context_text = "\n\n".join(context_parts)

    # Trim to max chars to avoid blowing out the context window
    if len(context_text) > _MAX_CONTEXT_CHARS:
        context_text = context_text[:_MAX_CONTEXT_CHARS - len(_TRUNCATED_SUFFIX)] + _TRUNCATED_SUFFIX

    return context_text, source_docs


def _format_results(raw_results: Any) -> tuple[str, list[dict]]:
    """Parse + render a single MCP call's raw output into (context_text, source_docs).

    Thin wrapper over _parse_result_items/_render_context for call sites that
    only ever issue one query (e.g. the RAG followup-from-history path isn't
    involved here — this is retrieval-side, used wherever a caller has exactly
    one raw_results payload rather than the multi-query fan-out this module
    otherwise merges via _merge_formatted_results).
    """
    plain_text, items = _parse_result_items(raw_results)
    if plain_text is not None:
        return plain_text, []
    return _render_context(_fit_to_budget(_tabulate_excerpts(_collapse_by_uri(items))))


_CONFIDENCE_RANK = {"VERY_HIGH": 3, "HIGH": 2, "MEDIUM": 1, "LOW": 0}
_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")


def _raise_confidence(held: dict, other: dict) -> None:
    if _CONFIDENCE_RANK.get(other["confidence"], -1) > _CONFIDENCE_RANK.get(held["confidence"], -1):
        held["confidence"] = other["confidence"]


def _collapse_by_uri(items: list[dict]) -> list[dict]:
    """Merge items sharing a URI into one entry per page.

    A page reaches here once per query variant and chunk, repeating most of its
    text. Keeps the first occurrence's position and title, joins text in arrival
    order minus repeated paragraphs (whitespace-insensitive), and keeps the
    highest confidence. Items without a URI are never merged.
    """
    order: list[tuple] = []
    groups: dict[tuple, dict] = {}

    for index, item in enumerate(items):
        uri = item["uri"]
        key = ("uri", uri) if uri else ("anon", index)
        group = groups.get(key)
        if group is None:
            groups[key] = {"item": dict(item), "seen": set(), "paragraphs": []}
            order.append(key)
            group = groups[key]
        else:
            _raise_confidence(group["item"], item)

        for paragraph in _PARAGRAPH_SPLIT.split(item["excerpt"]):
            paragraph = paragraph.strip()
            normalised = " ".join(paragraph.split())
            if not normalised or normalised in group["seen"]:
                continue
            group["seen"].add(normalised)
            group["paragraphs"].append(paragraph)

    collapsed: list[dict] = []
    for key in order:
        group = groups[key]
        merged_item = group["item"]
        merged_item["excerpt"] = "\n\n".join(group["paragraphs"])
        collapsed.append(merged_item)
    return collapsed


def _tabulate_excerpts(items: list[dict]) -> list[dict]:
    """Render flattened table rows in each excerpt as Markdown tables.

    Runs after ``_collapse_by_uri`` on purpose: while rows still carry their
    ``[section]`` prefix, identical tables under different sections stay
    distinct paragraphs. Converting earlier would make them identical and the
    paragraph dedup would drop the later section's table.
    """
    return [{**item, "excerpt": flattened_rows_to_markdown(item["excerpt"])} for item in items]


_PAGE_FLOOR_CHARS = 300
_PAGE_SHARE_CAP = 0.4
_MIN_PREFIX_CHARS = 60


def _cut_at_word(paragraph: str, room: int) -> str:
    """Prefix of ``paragraph`` within ``room`` chars, ended at a word boundary.

    The ellipsis marks the cut so a clipped sentence is not read as complete.
    """
    if room <= 1:
        return ""
    marker = " …"
    head = paragraph[: max(room - len(marker), 0)]
    boundary = head.rfind(" ")
    if boundary > len(head) // 2:
        head = head[:boundary]
    return head.rstrip() + marker


def _allocate_chars(lengths: list[int], available: int) -> list[int]:
    """Split ``available`` chars across pages given in rank order.

    Every page keeps a floor so none vanishes. The rest goes to higher-ranked
    pages first, each capped at a share of the budget so one long page cannot
    starve the next; anything still unspent is then handed out in rank order
    without the cap. Equal shares were tried first and cut the answer off the
    top-ranked page, which is the one most likely to hold it.
    """
    allowance = [min(length, _PAGE_FLOOR_CHARS) for length in lengths]
    spare = available - sum(allowance)
    cap = max(_PAGE_FLOOR_CHARS, int(available * _PAGE_SHARE_CAP))
    for ceiling_cap in (cap, None):
        for n, length in enumerate(lengths):
            if spare <= 0:
                return allowance
            ceiling = length if ceiling_cap is None else min(length, ceiling_cap)
            extra = max(0, min(ceiling - allowance[n], spare))
            allowance[n] += extra
            spare -= extra
    return allowance


def _fit_to_budget(items: list[dict], budget: int = _MAX_CONTEXT_CHARS) -> list[dict]:
    """Trim page text so the rendered context fits ``budget``.

    Items are in rank order. Plain truncation cuts whichever pages come last,
    so one long page can push another query's best result out entirely; see
    ``_allocate_chars`` for how space is shared. Text is cut at paragraph
    boundaries, keeping earliest first. When headers alone would exhaust the
    budget, the lowest-ranked pages are dropped so each kept page has room for
    its floor; callers list only the pages returned.
    """
    if not items:
        return items
    overheads = [len(_entry_header(i, item)) + 2 for i, item in enumerate(items, 1)]
    floors = [min(len(item["excerpt"]), _PAGE_FLOOR_CHARS) for item in items]
    keep = len(items)
    while keep > 1 and sum(overheads[:keep]) + sum(floors[:keep]) > budget:
        keep -= 1
    if keep < len(items):
        items, overheads = items[:keep], overheads[:keep]
    available = budget - sum(overheads)
    if available <= 0 or sum(len(i["excerpt"]) for i in items) <= available:
        return items

    allowance = _allocate_chars([len(item["excerpt"]) for item in items], available)

    fitted: list[dict] = []
    for item, limit in zip(items, allowance):
        if len(item["excerpt"]) <= limit:
            fitted.append(item)
            continue
        kept: list[str] = []
        used = 0
        for paragraph in _PARAGRAPH_SPLIT.split(item["excerpt"]):
            cost = len(paragraph) + (2 if kept else 0)
            if used + cost > limit:
                room = limit - used - (2 if kept else 0)
                if room >= _MIN_PREFIX_CHARS or not kept:
                    kept.append(_cut_at_word(paragraph, room))
                break
            kept.append(paragraph)
            used += cost
        fitted.append({**item, "excerpt": "\n\n".join(kept)})
    return fitted


def _dedup_key(item: dict) -> tuple[str, str, str]:
    """Identity of a retrieved chunk for de-duplication.

    Chunks of one page share uri and title, so the excerpt must be in the key or
    all but the first chunk per page are dropped. The chunk ``Id`` is not used:
    it differs between searches for identical text.
    """
    return (item["uri"], item["title"], " ".join(item["excerpt"].split()))


def _merge_formatted_results(raw_results_list: list[Any]) -> tuple[str, list[dict]]:
    """Merge multiple MCP calls' raw outputs (one per query variant) into a
    single (context_text, source_docs), de-duplicating documents that both
    query variants surfaced.

    Round-robins across the per-query item lists (query 1's #1, query 2's #1,
    query 1's #2, ...) rather than concatenating query 1 in full before query
    2, so a document unique to the second (e.g. raw-question) query still
    lands near the top of the context the LLM sees — not buried behind all of
    the first query's results. Falls back to plain-text concatenation if any
    call returned a non-JSON plain-text payload (rare; no items to interleave).
    """
    plain_text_parts: list[str] = []
    per_query_items: list[list[dict]] = []

    for raw_results in raw_results_list:
        plain_text, items = _parse_result_items(raw_results)
        if plain_text is not None:
            plain_text_parts.append(plain_text)
        elif items:
            per_query_items.append(items)

    if not per_query_items:
        combined = "\n\n".join(p for p in plain_text_parts if p)
        return combined[:_MAX_CONTEXT_CHARS], []

    seen: dict[tuple[str, str, str], dict] = {}
    merged: list[dict] = []
    max_len = max(len(items) for items in per_query_items)
    for idx in range(max_len):
        for items in per_query_items:
            if idx >= len(items):
                continue
            item = items[idx]
            key = _dedup_key(item)
            if key in seen:
                _raise_confidence(seen[key], item)
                continue
            item = dict(item)
            seen[key] = item
            merged.append(item)

    context_text, source_docs = _render_context(
        _fit_to_budget(_tabulate_excerpts(_collapse_by_uri(merged)))
    )
    if plain_text_parts:
        # Extremely unlikely mixed case (one call parsed as JSON, another was
        # plain text) — append the plain-text remainder rather than drop it.
        context_text = "\n\n".join([context_text] + plain_text_parts) if context_text else "\n\n".join(plain_text_parts)
        context_text = context_text[:_MAX_CONTEXT_CHARS]
    return context_text, source_docs
