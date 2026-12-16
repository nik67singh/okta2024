"""
Postprocess Node - Final node before END.

Responsibilities:
  1. Run OUTPUT guardrails on final LLM response
  2. If guardrail blocks output → substitute a safe response
  3. Extract source documents from ToolMessages in message history
  4. Set final_answer and sources in state

Handles all exit paths: natural exit, force_exit, fallback, guardrail-blocked input.

Injected: GuardrailService
"""
from observability import get_logger, ensure_request_context, emit_metric, emit_counter
import random
import re
import time
import json
from typing import Optional
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime
from agent_core.graph.state import AgentState, UserContext, _CLEAR
from agent_core.core.guardrails import GuardrailService
from agent_core.core.llm import get_tone_llm, astream_to_message
from agent_core.core.prompt_config import PromptConfig
from agent_core.services.prompts import PromptService
from agent_core.services.status import push_thinking_step, get_all_thinking_steps, get_branch_message_ids, reset_thinking_steps, THINKING_MESSAGE_ID
from agent_core.utils.text import DISCLAIMER_BLOCK_KEY, normalize_content, normalize_markdown

logger = get_logger(__name__)

# Randomized filler variants for the "almost done" status label.
# The failure-state message ("Something didn't go quite right...") stays hardcoded
# because it conveys a specific state the user needs to interpret.
_FINALIZING_VARIANTS = [
    "Almost there, finalizing the answer...",
    "Wrapping up...",
    "Final touches...",
    "Just polishing this off...",
    "Nearly done — cleaning up the response.",
    "One last look before sending...",
    "Almost ready...",
    "Tidying up the response...",
    "Last step — finalizing...",
    "Bringing it home...",
]

# Imported from PromptConfig — edit in src/core/prompt_config.py
SAFE_OUTPUT_MESSAGE = PromptConfig.SAFE_OUTPUT_MESSAGE

# Retrieval MCP tools. A call to one of these counts as knowledge_search when
# classifying run_type, even though it arrives through the same tool-call path
# as an action tool.
_KNOWLEDGE_TOOL_MARKERS = ("kendra", "search_knowledge_base")


# Markdown link destinations "](...)" and bare URLs. The disclaimer duplicate
# check compares these literally (underscores and case matter in URLs).
# A link destination may contain balanced parentheses ("…/policy(v2)_legal"),
# one level deep as in CommonMark. A bare URL stops before trailing sentence
# punctuation and closing emphasis, so "…/legal.", "**…/legal**" and "…/legal"
# are the same destination.
_URL_TOKEN = re.compile(
    r"(\]\((?:[^()\s]|\([^()\s]*\))*\)"
    r"|https?://[^\s*]+?(?=(?:\*+|_+)?[.,;:!?]*(?:\s|$)))"
)
# Wraps each URL token in the comparison form so substring matching only
# succeeds on whole tokens: ".../legal_support" must not match inside
# ".../legal_support_other" or ".../legal_support?x=1".
_URL_DELIM = "\x00"
# Leading "Disclaimer:" label on an authored disclaimer, bold or plain.
_DISCLAIMER_LABEL = re.compile(r"^\s*(?:\*\*|__)?\s*disclaimers?\s*:\s*(?:\*\*|__)?\s*", re.IGNORECASE)


def _disclaimer_key(text: str) -> str:
    """Identity of a disclaimer: its text without the label, trimmed.

    Rendering drops the label, so "**Disclaimer:** X" and "X" show the same
    notice and must dedupe to one; a label-only text is empty (no disclaimer).
    """
    return _DISCLAIMER_LABEL.sub("", text.strip(), count=1).strip()


def _is_knowledge_tool(tool_name: str) -> bool:
    lowered = (tool_name or "").lower()
    return any(marker in lowered for marker in _KNOWLEDGE_TOOL_MARKERS)


def _existing_turn_ai_message_id(state: dict) -> Optional[str]:
    """Return the id of the most recent AIMessage written *during this turn*.

    "This turn" means appended after the last HumanMessage — restricting the
    search prevents reusing a prior turn's AI id (which would corrupt history
    via add_messages dedup). Returns None when no upstream node has written an
    AIMessage yet, signalling that postprocess should mint a fresh one.
    """
    for msg in reversed(state.get("messages") or []):
        if isinstance(msg, HumanMessage):
            return None
        if isinstance(msg, AIMessage) and not getattr(msg, "tool_calls", None):
            return msg.id
    return None


class PostprocessNode:
    def __init__(self, guardrails: GuardrailService, prompts: PromptService):
        self.guardrails = guardrails
        self.prompts = prompts

    async def _apply_tone_wrapper(self, answer: str) -> str:
        """Rewrite `answer` using the LangSmith-hosted tone prompt.

        A pure text-in/text-out copy editor. Exactly 2 turns, no conversation
        state of any kind:
          system — the tone prompt (owns the voice rules AND the rewrite
                   directive + output contract).
          human  — the DRAFT to rewrite, verbatim and alone.

        Why nothing else is passed:
          - History was replayed here until it caused the draft to be confused
            with a prior turn's answer. The window held two AIMessages (a
            replayed answer and the draft) while the directive said "rewrite the
            most recent assistant message"; the model picked the older one and
            echoed a previous turn verbatim as this turn's reply (trace
            019fc754). Putting the draft in the HUMAN turn removes the
            ambiguity — there is no assistant turn to mis-select — but that also
            rules out replaying history, since prior turns before a human-turn
            draft would produce two consecutive user messages, which Bedrock
            Converse rejects.
          - The user's question isn't passed either. Every tone rule that used
            to lean on it is now expressed as a property of the DRAFT (preserve
            its length and depth; keep the intro it already has; apply empathy
            when its situation warrants it). Feeding the question back in would
            invite the model to ANSWER it instead of rewriting, which is the one
            real failure mode of the human-turn shape — and it would put
            untrusted user text into the system layer for no gain.

        This wrapper is intentionally tone-only. It must not second-guess,
        verify, remove, or reinterpret action outcomes from upstream skills.
        Returns the original answer on any fetch/LLM error so this step can
        never block a response.
        """
        if not answer or not answer.strip():
            return answer

        if not PromptConfig.ENABLE_TONE_WRAPPER:
            logger.debug("Tone wrapper disabled (ENABLE_TONE_WRAPPER=false)")
            return answer

        try:
            tone_prompt = await self.prompts.get_prompt_optional(
                PromptConfig.TONE_PROMPT_NAME
            )
            if not tone_prompt:
                return answer
            llm = await get_tone_llm()

            # Tone-only: free-form text response (no structured output needed).
            tone_messages = [
                SystemMessage(content=tone_prompt),
                HumanMessage(content=answer),
            ]
            _llm_start = time.time()
            response = await astream_to_message(llm, tone_messages)
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)
            usage = getattr(response, "usage_metadata", None) or {}
            model_id = getattr(response, "response_metadata", {}).get("model_id", "unknown")
            toned = normalize_content(getattr(response, "content", "")) or ""

            if not toned.strip():
                logger.warning("Tone wrapper returned empty output; using original")
                return answer
            logger.info(
                "Tone wrapper applied",
                event_type="llm_invocation",
                node_name="postprocess",
                phase="core_agent",
                latency_ms=_llm_latency_ms,
                model_id=model_id,
                input_tokens=usage.get("input_tokens") or usage.get("prompt_tokens"),
                output_tokens=usage.get("output_tokens") or usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
                chars_before=len(answer),
                chars_after=len(toned),
                grounding_checked=False,
            )
            emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds", dimensions={"model_id": model_id, "node_name": "postprocess"})
            return toned
        except Exception as e:
            logger.warning(
                f"Tone wrapper failed: {e}",
                exc_info=True,
                event_type="llm_invocation",
                node_name="postprocess",
                phase="core_agent",
            )
            emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "postprocess"})
            return answer

    async def __call__(
        self,
        state: AgentState,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        logger.debug("PostprocessNode started")
        ensure_request_context(state)

        # Extract user_id from Runtime context (required field)
        user_id = "unknown"
        if runtime and runtime.context:
            user_id = runtime.context.get("user_id") or "unknown"
        agent_name = state.get("agent_name")
        if not state.get("final_answer"):
            push_thinking_step("postprocess", random.choice(_FINALIZING_VARIANTS))

        # ── Collect status trail early for guardrail-blocked short-circuit ─
        # (will be re-captured later for the normal path)

        # ── If input was blocked, short-circuit ──────────────────
        if state.get("guardrail_status") == "blocked":
            logger.info("Input was guardrail-blocked — returning safe message")
            push_thinking_step("postprocess", "Something didn't go quite right — can't proceed with this one.")

            # Tone wrapper is intentionally skipped here: this message is already
            # user-friendly, and skipping it avoids an extra LLM call (and any
            # tone-drift) on a path that just refuses. It names the coarse block
            # reason (profanity / topic / content) without leaking specifics.
            blocked_message = PromptConfig.blocked_input_message(
                state.get("guardrail_block_category")
            )

            # ── Session completion log for blocked sessions ────────
            session_start = state.get("_session_start_ms")
            duration_ms = round(time.time() * 1000 - session_start) if session_start else None
            channel = state.get("_channel") or "unknown"
            domains = list(dict.fromkeys(state.get("_domains_routed") or []))
            primary_domain = domains[0] if domains else "unknown"

            logger.info(
                "Session complete",
                event_type="session_complete",
                duration_ms=duration_ms,
                session_id=state.get("session_id"),
                user_id=user_id,
                domains=domains,
                resolution_type="blocked",
                is_fast_path=False,
                skills_loaded=[],
                skill_count=0,
                answer_chars=len(blocked_message),
                source_count=0,
            )
            if duration_ms is not None:
                emit_metric(
                    "SessionDuration", duration_ms,
                    unit="Milliseconds",
                    dimensions={"agent_name": agent_name or "unknown", "domain": primary_domain, "resolution_type": "blocked"},
                )

            return {
                "final_answer": blocked_message,
                "_resolution_type": "blocked",
                "messages": [AIMessage(
                    content=blocked_message,
                    response_metadata={
                        "status_trail": get_all_thinking_steps(),
                        "sources": [],
                        "guardrail_reason": state.get("guardrail_reason"),
                    },
                )],
            }

        # ── Extract final answer ─────────────────────────────────
        final_answer = self._extract_final_answer(state)

        # ── Normalize list-type content (some LLMs return content blocks) ─
        final_answer = normalize_content(final_answer)

        # ── Run output guardrails (Bedrock profanity check) ─────────────────
        output_blocked = False
        if final_answer:
            result = await self.guardrails.check_output(final_answer)
            if not result.passed:
                logger.warning("Output guardrail blocked",
                    event_type="output_guardrail_blocked",
                    reason=result.reason,
                )
                emit_counter("GuardrailBlock", dimensions={"block_type": "output", "reason": result.reason or "profanity"})
                final_answer = result.modified_content or SAFE_OUTPUT_MESSAGE
                output_blocked = True
            elif result.modified_content:
                logger.info("Using guardrail-modified output")
                final_answer = result.modified_content

        # ── Blocked topics check (per-skill guardrail) ───────────
        if final_answer:
            checked_answer = self._check_blocked_topics(state, final_answer)
            output_blocked = output_blocked or checked_answer != final_answer
            final_answer = checked_answer

        # ── Tone wrapper (tone-only) ────────────────────────────────────
        # Do not run action-grounding checks here: tool outcomes are already
        # produced upstream, and postprocess must not second-guess them.
        # Blocked-topic answers are already user-friendly canned messages —
        # skip tone to avoid an extra LLM call and prevent tone-drift on a
        # path that just refuses (mirrors the guardrail_status=="blocked" path).
        # A turn that ends on an A2UI component also skips tone: its text is a
        # fixed lead-in to the component, and rewording it adds nothing.
        a2ui_components = state.get("a2ui_components") or []
        if (
            final_answer
            and not state.get("skill_blocked")
            and state.get("category_agent_unavailable") is not True
            and not a2ui_components
        ):
            final_answer = await self._apply_tone_wrapper(final_answer)

        # Deterministic markdown cleanup (large headers, emoji). Runs regardless
        # of the tone wrapper so output is consistent when the wrapper is off.
        if final_answer:
            final_answer = normalize_markdown(final_answer)

        # ── Per-skill response disclaimers (BTGAI-4126) ─────────────────
        # Appended last so neither the tone wrapper nor markdown cleanup can
        # reword them: the text must reach the user exactly as authored.
        # Refusals and non-skill replies carry none.
        disclaimer_block = ""
        if (
            final_answer
            and not output_blocked
            and not state.get("skill_blocked")
            and state.get("category_agent_unavailable") is not True
            and not a2ui_components
            and self._derive_resolution_type(state) != "fallback"
        ):
            final_answer, disclaimer_block = self._append_disclaimers(
                final_answer, self._collect_disclaimers(state)
            )

        # ── Extract sources from upfront retrieval + ToolMessages ─
        # Computed locally for logging only; no longer written to state.
        # Frontend reads sources from response_metadata on individual AIMessages.
        sources = self._merge_sources(state)

        logger.info("Postprocess complete", answer_chars=len(final_answer or ''), source_count=len(sources))

        # ── Snapshot status trail NOW (after all push_thinking_step calls) ─
        # Use get_all_thinking_steps() to capture steps from ALL branches
        # (outer graph + parallel skill branches), not just the default key.
        # Steps are sorted chronologically via the internal _seq counter.
        status_trail = get_all_thinking_steps()

        # ── Consolidate UI: push ALL steps into one UI message ─────────
        # During streaming, parallel branches push to separate message IDs
        # for real-time isolation.  Now that all branches have completed,
        # replace the outer-graph card with the full chronological list and
        # neutralize the per-branch cards so thread history exposes a single
        # ordered list of steps in the "agent-thinking-steps" entry.
        branch_ids = get_branch_message_ids()
        try:
            from langgraph.graph.ui import push_ui_message

            # Overwrite the main thinking card with consolidated steps
            push_ui_message(
                name="thinking",
                props={"steps": status_trail},
                id=THINKING_MESSAGE_ID,
            )
            # Neutralize branch-specific cards (empty steps + merged flag)
            for branch_id in branch_ids:
                push_ui_message(
                    name="thinking",
                    props={"steps": [], "merged": True},
                    id=branch_id,
                )
        except (LookupError, Exception) as exc:
            logger.debug(f"UI consolidation skipped (no stream context): {exc!r}")

        # Cleanup: free the in-memory accumulators for this run now that
        # the trail has been captured. Prevents unbounded growth of
        # _step_accumulators across completed runs.
        reset_thinking_steps()

        # ── Session completion log ─────────────────────────────────
        session_start = state.get("_session_start_ms")
        duration_ms = round(time.time() * 1000 - session_start) if session_start else None
        # Derive skills_loaded inline — no state field needed.
        reasoning_steps = state.get("reasoning_steps") or []
        if reasoning_steps:
            admitted_skills = (state.get("router_result") or {}).get("admitted_skills") or []
            skill_domain_map = {
                s["skill_name"]: (s.get("category_name") or "unknown")
                for s in admitted_skills if s.get("skill_name")
            }
            skills_loaded = []
            seen: set[str] = set()
            skills_with_domain = []
            for step in reasoning_steps:
                name = step.get("skill", "unknown")
                skills_loaded.append({"skill_name": name, "status": step.get("status", "unknown")})
                if name and name not in seen:
                    seen.add(name)
                    skills_with_domain.append({
                        "skill_name": name,
                        "domain": skill_domain_map.get(name, "unknown"),
                    })
        else:
            active = state.get("active_skill") or {}
            skills_loaded = [{"skill_name": active.get("skill_name", "unknown")}] if active else []
            if active.get("skill_name"):
                skills_with_domain = [{
                    "skill_name": active["skill_name"],
                    "domain": (active.get("category_name") or "unknown"),
                }]
            else:
                skills_with_domain = []

        # ── Derive resolution_type ─────────────────────────────────
        resolution_type = self._derive_resolution_type(state)
        domains = list(dict.fromkeys(state.get("_domains_routed") or []))  # deduplicated, order-preserved
        channel = state.get("_channel") or "unknown"
        primary_domain = domains[0] if domains else "unknown"

        logger.info(
            "Session complete",
            event_type="session_complete",
            duration_ms=duration_ms,
            session_id=state.get("session_id"),
            user_id=user_id,
            domains=domains,
            resolution_type=resolution_type,
            is_fast_path=state.get("is_fast_path", False),
            skills_loaded=skills_loaded,
            skill_count=len(skills_loaded),
            answer_chars=len(final_answer or ""),
            source_count=len(sources),
        )

        # ── EMF metrics ────────────────────────────────────────────
        if duration_ms is not None:
            emit_metric(
                "SessionDuration", duration_ms,
                unit="Milliseconds",
                dimensions={"agent_name": state.get("agent_name") or "unknown", "domain": primary_domain, "resolution_type": resolution_type},
            )
        # ── Carry forward the active skill for follow-up detection ───
        result = {
            "final_answer": final_answer or "",
            "_resolution_type": resolution_type,
        }

        # ── Attach status trail + sources to response_metadata ─────
        # Every turn's AIMessage gets the full status trail and merged
        # source objects ({uri, title}) so the frontend can render
        # rich citation chips from message history without a separate state field.
        source_list = [
            {"uri": s["uri"], "title": s.get("title", "")}
            for s in sources
            if s.get("uri")
        ]
        _meta = {"status_trail": status_trail, "sources": source_list, "skills": skills_with_domain}
        # A2UI components travel the same way as sources: on the turn's
        # AIMessage, so thread history carries them to the client (see
        # services/tools/a2ui.py). The run completes — no pause.
        if a2ui_components:
            _meta["a2ui"] = a2ui_components
        # Lets replayed history drop the block so the model never copies it.
        if disclaimer_block:
            _meta[DISCLAIMER_BLOCK_KEY] = disclaimer_block

        # If an upstream node (reasoner_think on the direct-answer path, or
        # model_node on the action/hybrid skill path) already appended an
        # AIMessage for this turn, reuse its id so the add_messages reducer
        # replaces it in place. Otherwise append a fresh one. This keeps the
        # toned content + status_trail/sources on a single message and
        # prevents the duplicate-bubble UI bug from a stale gate that fired
        # only when reasoning_steps was non-empty.
        result["messages"] = [AIMessage(
            id=_existing_turn_ai_message_id(state),
            content=final_answer or "",
            response_metadata=_meta,
        )]
        router_result = state.get("router_result")
        # _domains_routed has 2+ entries only on a genuine multi-skill parallel turn.
        # In that case router_result reflects whichever subgraph branch finished last —
        # NOT necessarily the skill the user will follow up on.  Clear previous_skill
        # so Turn 2 always does fresh routing instead of blindly fast-pathing to the
        # wrong skill.
        _domains_routed = list(dict.fromkeys(state.get("_domains_routed") or []))
        _is_multi_skill_turn = len(_domains_routed) >= 2
        if _is_multi_skill_turn:
            result["previous_skill"] = None
            # Populate previous_skills with ALL skills from this multi-skill turn
            # so followup_check can identify which skill the user's followup targets.
            admitted_skills = (router_result or {}).get("admitted_skills") or []
            reasoning_steps = state.get("reasoning_steps") or []
            _skill_names_used = {step.get("skill", "") for step in reasoning_steps}
            _prev_skills = []
            for s in admitted_skills:
                if s.get("skill_name") in _skill_names_used:
                    _prev_skills.append({
                        "skill_id": s.get("skill_id", ""),
                        "skill_name": s.get("skill_name", ""),
                        "skill_description": s.get("skill_description", ""),
                        "category_name": s.get("category_name", ""),
                    })
            # Fallback: if reasoning_steps didn't match admitted_skills names,
            # include all admitted skills so followup_check has full context.
            if not _prev_skills and admitted_skills:
                _prev_skills = [
                    {
                        "skill_id": s.get("skill_id", ""),
                        "skill_name": s.get("skill_name", ""),
                        "skill_description": s.get("skill_description", ""),
                        "category_name": s.get("category_name", ""),
                    }
                    for s in admitted_skills
                ]
            result["previous_skills"] = _prev_skills if _prev_skills else None
        elif isinstance(router_result, dict) and router_result.get("skill_id"):
            # Don't anchor the next turn to a skill the user explicitly rejected.
            # followup_check's dissatisfaction handler coerces to "unrelated" when
            # previous_skill is absent, preventing retry_same re-dispatch of a
            # rejected action (which would re-trigger the HITL dialog).
            if state.get("skill_status") == "rejected":
                result["previous_skill"] = None
                result["previous_skills"] = None
            else:
                # Include skill_description so followup_check can better classify.
                # Prefer active_skill; on the reasoner path it's reset to None,
                # so fall back to admitted_skills inside router_result.
                skill_desc = ""
                active_skill = state.get("active_skill") or {}
                if active_skill.get("skill_description"):
                    skill_desc = active_skill["skill_description"]
                else:
                    target_id = router_result["skill_id"]
                    for s in (router_result.get("admitted_skills") or []):
                        if s.get("skill_id") == target_id:
                            skill_desc = s.get("skill_description", "")
                            break
                result["previous_skill"] = {
                    "skill_id": router_result["skill_id"],
                    "skill_name": router_result.get("skill_name", ""),
                    "skill_description": skill_desc,
                    "category_name": router_result.get("category_name", ""),
                }
                # Also set previous_skills (list) for consistency with multi-skill path
                result["previous_skills"] = [result["previous_skill"]]

        # Tag the root trace run while graph is still executing (before
        # LangGraph seals the run — after that, updates get 409 Conflict).
        # Must await here; fire-and-forget arrives too late.
        is_multi_turn = self._derive_is_multi_turn(state)
        await self._tag_root_run(
            skills_loaded,
            skills_with_domain=skills_with_domain,
            run_type=self._derive_run_type(state),
            is_fast_path=bool(state.get("is_fast_path", False)),
            is_multi_turn=is_multi_turn,
            turn_count=self._derive_turn_count(state, is_multi_turn),
            config=config,
        )

        # Clear transient within-turn fields from the terminal checkpoint.
        # These all reset via default_per_turn_state at the START of the next turn,
        # but without clearing here they bloat the checkpoint returned by the thread API.
        result["skill_messages"] = []
        result["skill_tool_configs"] = _CLEAR
        result["router_result"] = _CLEAR
        result["active_skill"] = _CLEAR
        # A resolved HITL record can outlive the subgraph that cleared it: the
        # subgraph exits with pending_hitl=None, which _keep_latest reads as "no
        # update", so on the fast path (no reasoner_think reset) the parent's
        # terminal copy survives. postprocess is never reached while awaiting.
        result["pending_hitl"] = _CLEAR
        result["near_miss_skills"] = None
        result["execution_plan"] = None
        result["skill_guardrail_config"] = _CLEAR
        result["pii_policy"] = _CLEAR
        result["escalation_rule"] = _CLEAR

        return result

    async def _tag_root_run(
        self,
        skills_loaded: list[dict],
        skills_with_domain: list[dict],
        run_type: str,
        is_fast_path: bool,
        is_multi_turn: bool,
        turn_count: int,
        config: Optional[RunnableConfig],
    ) -> None:
        """Attach turn-level tags to the root graph run AND the postprocess span.

        Both copies are written because they serve different purposes:
        LangSmith tag filters only match ROOT runs, so the root copy is what
        makes a trace findable by e.g. run_type:hybrid; the node copy is purely
        for reading the tags off the node in the trace tree. The node copy is
        never a substitute for the root one.

        get_current_run_tree() returns the *node* span, so it covers the second
        case directly. For the root graph run we find its Run object in the
        tracer's run_map and mutate the tags in-place — so when the tracer sends
        its final update, our tags are included natively (a separate update call
        races the tracer and comes back 409 Conflict).

        Produces: skill_count:<n>, is_fastpath:<bool>, is_multi_turn:<bool>,
        multi_turn_count:<n> (user turns so far, current one included),
        run_type:<kind>, skills:<a,b,...> (executed skill names), and
        skill_categories:<x,y,...> (the distinct categories those skills belong
        to — ``skill_category.category_name`` in the DB).

        Both list tags cover only what actually RAN this turn — skills the
        router merely admitted but never executed are not tagged.
        """
        # Sanitize skill names and dedupe after sanitization to ensure unique tags
        def _sanitize(name: str) -> str:
            return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)

        skill_tags: list[str] = [
            f"skill_count:{len(skills_loaded)}",
            f"is_fastpath:{'true' if is_fast_path else 'false'}",
            f"is_multi_turn:{'true' if is_multi_turn else 'false'}",
            f"multi_turn_count:{turn_count}",
            f"run_type:{run_type}",
        ]
        # skills / skill_categories are single comma-joined tags, not one tag
        # per value. Safe to join on "," because _sanitize maps any comma in a
        # name to "_", so the delimiter can never appear inside a value.
        # Omitted entirely when nothing ran (fallback turns) — skill_count:0
        # already carries that signal.
        def _joined(values: list[str]) -> str:
            deduped = list(dict.fromkeys(_sanitize(v) for v in values if v))
            return ",".join(deduped)

        names = _joined([str(s.get("skill_name", "")).strip() for s in skills_loaded])
        if names:
            skill_tags.append(f"skills:{names}")

        # Category of each skill that actually ran. skills_with_domain carries
        # category_name as "domain" (already cross-referenced against
        # router_result.admitted_skills), falling back to "unknown".
        categories = _joined([str(s.get("domain", "")).strip() for s in skills_with_domain])
        if categories:
            skill_tags.append(f"skill_categories:{categories}")

        def _apply(target) -> None:
            """Append the tags this target is missing, mutating tags in place.

            In-place is required for the root Run: the tracer holds that same
            object and sends it via run.patch() at graph end, so reassigning
            .tags to a new list would be dropped.
            """
            if target.tags is None:
                target.tags = []
            existing = set(target.tags)
            for tag in skill_tags:
                if tag not in existing:
                    target.tags.append(tag)
                    existing.add(tag)  # guard against dupes within skill_tags

        try:
            from langsmith.run_helpers import get_current_run_tree

            rt = get_current_run_tree()
            if not rt:
                logger.info("Skipping LangSmith run tagging (no active run tree)")
                return

            # Tag the postprocess node span itself so the tags are readable on
            # the node in the trace tree. The root run is tagged separately
            # below and is the copy LangSmith tag FILTERS match — a tag on this
            # span alone will not surface the trace in a search, so this is an
            # addition to root tagging, never a substitute for it.
            _apply(rt)

            # ── Collect run hierarchy info for diagnostics ────────
            node_run_id = str(getattr(rt, "id", ""))
            trace_id = str(getattr(rt, "trace_id", "") or "")
            parent_run_id = str(getattr(rt, "parent_run_id", "") or "")

            logger.info(
                "LangSmith run hierarchy (postprocess node)",
                node_run_id=node_run_id,
                trace_id=trace_id,
                parent_run_id=parent_run_id,
            )

            # ── Resolve the root run ID ──────────────────────────
            # parent_run_id is the graph-level run (what shows as root
            # in LangSmith UI). Fall back to trace_id if unavailable.
            target_id = parent_run_id if parent_run_id and parent_run_id != node_run_id else trace_id

            if not target_id or target_id == node_run_id:
                # No parent to resolve — the node span is already tagged above,
                # so the tags survive; they just won't be filterable.
                logger.warning(
                    "Could not resolve parent run — tags applied to node span only"
                )
                return

            # ── Tag the root run via the tracer's in-memory Run object ──
            # Previous approaches (Client.update_run, raw PATCH) both
            # fail because the LangChainTracer later calls run.patch()
            # which sends ALL fields — overwriting our tags and/or
            # auto-setting end_time.  Instead, mutate the Run object
            # in the tracer's run_map BEFORE the tracer sends it.
            # When the graph finishes and the tracer fires run.patch(),
            # our tags are included natively — no race, no extra API call.
            tagged = False
            from langchain_core.tracers.langchain import LangChainTracer

            callbacks = (config or {}).get("callbacks")
            if callbacks and hasattr(callbacks, "handlers"):
                for handler in callbacks.handlers:
                    if isinstance(handler, LangChainTracer):
                        root_run = handler.run_map.get(target_id)
                        if root_run is not None:
                            _apply(root_run)
                            tagged = True
                            logger.info(
                                "Tagged root run and postprocess node span",
                                tags_added=skill_tags,
                                target_run_id=target_id,
                                node_run_id=node_run_id,
                            )
                        break

            if not tagged:
                # Node span keeps the tags (applied above); only the filterable
                # root copy is missing.
                logger.warning(
                    "Could not find root run in tracer run_map — "
                    "tags applied to node span only",
                    target_run_id=target_id,
                )

        except Exception as e:
            logger.warning(f"Failed to tag LangSmith root run: {e}", exc_info=True)

    @staticmethod
    def _build_execution_manifest(state: AgentState) -> dict:
        """Build a structured manifest of what actually ran this turn for grounding verification.

        Combines two sources:
        - ``_skills_loaded``           skill metadata (accumulator — covers all skills this turn)
        - ``reasoning_steps``          per-skill outcomes (single source of truth — fast path
                                       and reasoner path both write here via the idempotent
                                       merge_reasoning_steps reducer).
        - ``last_turn_tool_calls``     [{name, status}] accumulated by execute_mcp_tool across
                                       all ReAct iterations; status is "success" or "error"

        Returns:
            {
                "skills": [{"skill_name", "skill_type", "status", "result_summary"}],
                "tool_calls": [{"tool_name", "status"}],
            }
        """
        # ── Skills with outcomes ─────────────────────────────────────────
        skills: list[dict] = []
        skills_loaded = state.get("_skills_loaded") or []
        reasoning_steps = state.get("reasoning_steps") or []

        # Build a lookup: skill_name → outcome
        outcome_by_skill: dict[str, dict] = {}
        for step in reasoning_steps:
            name = step.get("skill", "")
            if name:
                outcome_by_skill[name] = step

        if skills_loaded:
            for s in skills_loaded:
                skill_name = s.get("skill_name", "unknown")
                outcome = outcome_by_skill.get(skill_name, {})
                skills.append({
                    "skill_name": skill_name,
                    "skill_type": s.get("skill_type", "unknown"),
                    # outcome.status is most accurate; fall back to outer skill_status (fast path)
                    "status": outcome.get("status") or state.get("skill_status") or "invoked",
                    "result_summary": (outcome.get("result") or "")[:300],
                })
        elif reasoning_steps:
            # Fallback when _skills_loaded is empty (should not happen, but be safe)
            for step in reasoning_steps:
                skills.append({
                    "skill_name": step.get("skill", "unknown"),
                    "skill_type": "unknown",
                    "status": step.get("status", "unknown"),
                    "result_summary": (step.get("result") or "")[:300],
                })

        # ── MCP tool calls from last_turn_tool_calls ──────────────────────────
        # Accumulated by execute_mcp_tool across all ReAct iterations this turn;
        # status reflects actual execution outcome ("success" or "error").
        tool_calls: list[dict] = [
            {"tool_name": entry.get("name", "unknown"), "status": entry.get("status", "unknown")}
            for entry in (state.get("last_turn_tool_calls") or [])
        ]

        return {"skills": skills, "tool_calls": tool_calls}

    def _merge_sources(self, state: AgentState) -> list[dict]:
        """
        Merge sources from all paths:
          1. Upfront retrieval source_docs (skill_messages[0].response_metadata — fast path)
          2. ToolMessages in conversation (action tool calls)
          3. reasoning_steps[].sources (reasoner/multi-skill path)
        Deduplicate by URI.
        """
        # source_docs from fast-path retrieval_executor
        upfront: list[dict] = []
        for msg in (state.get("skill_messages") or []):
            if isinstance(msg, SystemMessage):
                upfront = (msg.response_metadata or {}).get("source_docs") or []
                break

        # Sources from reasoning_steps (multi-skill reasoner path)
        from_steps: list[dict] = []
        for step in (state.get("reasoning_steps") or []):
            from_steps.extend(step.get("sources") or [])

        from_tools = self._extract_sources(state)

        seen: set = set()
        merged: list[dict] = []
        for s in upfront + from_steps + from_tools:
            uri = s.get("uri", "")
            if uri and uri in seen:
                continue
            if uri:
                seen.add(uri)
            merged.append(s)
        return merged[:10]

    def _extract_final_answer(self, state: AgentState) -> str:
        """Extract the final answer for this turn.

        Priority:
          1. final_answer — set by CollectResultNode (fast path) or reasoner
          2. Last AIMessage in messages without tool_calls — set by model_node
             for action/hybrid skills.  Constrain to the CURRENT turn only by
             looking only at messages appended after the last HumanMessage.
        """
        # ── 1. Pre-set final_answer (fast-path collect_result / reasoner) ─
        if state.get("final_answer"):
            return state["final_answer"]

        # ── 2. Action / model_node answer (only from current turn) ────────
        # Walk messages in reverse; stop searching once we pass the most
        # recent HumanMessage so we never return a stale prior-turn reply.
        from langchain_core.messages import HumanMessage as _HM
        found_human = False
        for msg in reversed(state.get("messages", [])):
            if isinstance(msg, _HM):
                found_human = True
                continue          # keep scanning past it for an AIMessage
            if found_human and isinstance(msg, AIMessage):
                if hasattr(msg, "tool_calls") and msg.tool_calls:
                    continue
                if isinstance(msg.content, str):
                    return msg.content
                return normalize_content(msg.content)
        return ""

    # ── Response disclaimer helpers ────────────────────────────────────

    @staticmethod
    def _collect_disclaimers(state: AgentState) -> list[str]:
        """Distinct response disclaimers of the skills that produced this reply.

        Fast path: the one ``active_skill``'s disclaimer. Reasoner path: one per
        skill that ran (``reasoning_steps``) and has a disclaimer, ordered by
        router match — ``router_result.admitted_skills`` is sorted by match
        confidence, so the order is stable even when parallel skills finish in
        a different order. Skills absent from that list follow it, in the order
        they ran. Texts that are identical once the leading ``Disclaimer:``
        label and surrounding whitespace are ignored appear once (the first is
        kept); text that is blank, or only a label, counts as no disclaimer;
        kept text is exactly as authored. Returns [] when the reply was a
        blocked-topic refusal.
        """
        def _clean(text) -> Optional[str]:
            return text if isinstance(text, str) and _disclaimer_key(text) else None

        reasoning_steps = state.get("reasoning_steps") or []
        if not reasoning_steps:
            _active = state.get("active_skill")
            text = _clean(_active.get("response_disclaimer")) if isinstance(_active, dict) else None
            return [text] if text else []

        # The reasoner passes a blocked step's message through verbatim as the
        # whole reply, so the turn is a refusal.
        if reasoning_steps[-1].get("status") == "blocked":
            return []

        admitted = (state.get("router_result") or {}).get("admitted_skills") or []
        match_rank = {s.get("skill_name"): i for i, s in enumerate(admitted) if s.get("skill_name")}
        candidates = sorted(
            (
                (match_rank.get(step.get("skill"), len(match_rank) + run_idx), text)
                for run_idx, step in enumerate(reasoning_steps)
                if step.get("status") != "blocked"
                and (text := _clean(step.get("response_disclaimer")))
            ),
            key=lambda c: c[0],
        )

        disclaimers: list[str] = []
        seen: set[str] = set()
        for _, text in candidates:
            key = _disclaimer_key(text)
            if key not in seen:
                seen.add(key)
                disclaimers.append(text)
        return disclaimers

    @staticmethod
    def _disclaimer_block(disclaimers: list[str]) -> str:
        """Render the disclaimers as the text appended to the answer.

        One disclaimer: a bold ``Disclaimer`` heading, a hard line break, then
        the text as authored. Several: a bold ``Disclaimers`` heading directly
        followed (single newline, no blank line) by a Markdown list with one
        item each, in the given order — the same shape the model uses for its
        own bold-labelled lists, so the chat UI renders real bullets with a
        hanging indent and no gap under the heading. A leading ``Disclaimer:``
        label (bold or plain) is dropped from the text since the heading
        already says it; everything after it is kept as authored. In a list,
        continuation lines are indented so a multi-line disclaimer stays in
        its bullet.
        """
        disclaimers = [d for d in disclaimers if _disclaimer_key(d)]
        if not disclaimers:
            return ""

        def _unlabeled(text: str) -> str:
            match = _DISCLAIMER_LABEL.match(text)
            return text[match.end():] if match else text

        if len(disclaimers) == 1:
            return "**Disclaimer**  \n" + _unlabeled(disclaimers[0])

        def _bullet(text: str) -> str:
            first, *rest = _unlabeled(text.strip()).splitlines()
            return "\n".join([f"- {first}", *(f"  {line}" if line.strip() else "" for line in rest)])

        return "**Disclaimers**\n" + "\n".join(_bullet(d) for d in disclaimers)

    @staticmethod
    def _strip_model_disclaimers(answer: str, disclaimers: list[str]) -> str:
        """Remove model-written copies of the disclaimers from the answer.

        The model may reproduce a disclaimer it saw (a prior turn, the interim
        reasoner rule), whole or cut short. Copies at the END of the answer are
        removed so the platform-appended block is the only copy:

        - A trailing span of paragraphs (which may cross blank lines, for a
          multi-paragraph disclaimer) that is a disclaimer, a block heading,
          the beginning of a disclaimer covering at least half of it (so a
          short ordinary sentence never counts), or a whole disclaimer plus
          closing punctuation. A paragraph with extra words is never a copy.
          Each line of a copied bulleted block is checked on its own.
        - A last paragraph that ENDS with a whole disclaimer: only that
          disclaimer is cut, and the answer text before it in the paragraph is
          kept.

        The answer is cut at its original character offsets, so any text that
        is kept — including whitespace inside code blocks — is unchanged, and
        an answer with no copy is returned untouched. The comparison ignores
        whitespace, case and bold/italic markers, but link destinations and
        bare URLs are compared literally as whole tokens.
        """
        def _comparable(text: str) -> str:
            parts = []
            for i, chunk in enumerate(_URL_TOKEN.split(text)):
                if i % 2:  # captured URL / link destination: verbatim, whole-token
                    parts.append(f"{_URL_DELIM}{chunk}{_URL_DELIM}")
                else:
                    parts.append(chunk.replace("*", "").replace("_", "").lower())
            return " ".join("".join(parts).split())

        targets = []
        for d in disclaimers:
            full = _comparable(d)
            targets.append((full, _comparable(_DISCLAIMER_LABEL.sub("", d.strip(), count=1))))

        def _matches(text: str) -> bool:
            """Whole text is a disclaimer (trailing punctuation aside), a block
            heading, or a prefix of one covering at least half of it. Extra
            WORDS never count, so no answer text is ever treated as a copy."""
            p = _comparable(re.sub(r"^\s*[-•]\s+", "", text))
            if not p:
                return False
            if p in ("disclaimer", "disclaimers", "disclaimer:", "disclaimers:"):
                return True  # heading of a copied block
            for pair in targets:
                for target in pair:
                    if target.startswith(p) and len(p) * 2 >= len(target):
                        return True  # whole, or cut short
                    if p.startswith(target) and not p[len(target):].strip(" .,;:!?"):
                        return True  # whole, plus closing punctuation
            return False

        def _is_copy(span: str) -> bool:
            if _matches(span):
                return True
            lines = [line for line in span.splitlines() if line.strip()]
            return len(lines) > 1 and all(_matches(line) for line in lines)

        # Paragraph start offsets in the ORIGINAL text, so whatever is kept is
        # an untouched prefix of the answer.
        starts = [0] + [m.end() for m in re.finditer(r"\n[ \t]*\n\s*", answer)]
        starts = [s for s in starts if answer[s:].strip()]
        cut = len(answer)
        # Trailing spans, shortest first. A span that is a copy is removed
        # with everything after it; the first paragraph is never removed whole.
        for i in range(len(starts) - 1, 0, -1):
            if _is_copy(answer[starts[i]:cut]):
                cut = starts[i]
                continue
            # Multi-paragraph copy: try this paragraph joined with earlier ones.
            for j in range(i - 1, 0, -1):
                if _is_copy(answer[starts[j]:cut]):
                    cut = starts[j]
                    break
            else:
                break
        if cut < len(answer):
            return answer[:cut].rstrip()

        # Last paragraph ends with a whole disclaimer after answer text: keep
        # the text, cut only the disclaimer. Matched on the comparable form,
        # then mapped back to a sentence boundary in the original.
        last = starts[-1] if starts else 0
        tail = answer[last:]
        tail_cmp = _comparable(tail)
        for pair in targets:
            for target in pair:
                if target and tail_cmp.endswith(target) and tail_cmp != target:
                    for m in reversed(list(re.finditer(r"(?<=[.!?:;)])\s+", tail))):
                        if _comparable(tail[m.end():]) == target:
                            return answer[: last + m.start()].rstrip()
        return answer

    @classmethod
    def _append_disclaimers(cls, answer: str, disclaimers: list[str]) -> tuple[str, str]:
        """Append the disclaimer block, replacing any model-written copies.

        Returns ``(answer_with_block, block)``; ``block`` is "" when there is
        nothing to append. The block is recorded on the message so replayed
        history can strip it (``utils.text.without_disclaimer_block``).
        """
        block = cls._disclaimer_block(disclaimers)
        if not block:
            return answer, ""
        body = cls._strip_model_disclaimers(answer, disclaimers)
        return f"{body.rstrip()}\n\n{block}", block

    # ── Per-skill guardrail helpers ────────────────────────────────────

    @staticmethod
    def _check_blocked_topics(state: AgentState, answer: str) -> str:
        """Check if the model's answer references any blocked topics.

        Topics come from escalation_rule.rules where type="escalation_message".
        """
        _er = state.get("escalation_rule")
        escalation_rule = _er if isinstance(_er, dict) else {}
        blocked_topics: list[str] = []
        for rule in (escalation_rule.get("rules") or []):
            if rule.get("type") == "escalation_message":
                blocked_topics.extend(rule.get("topics") or [])

        if not blocked_topics:
            return answer

        answer_lower = answer.lower()
        for topic in blocked_topics:
            if topic.lower() in answer_lower:
                logger.warning("Blocked topic detected in response",
                    event_type="output_guardrail_blocked",
                    reason="blocked_topic",
                    blocked_topic=topic,
                )
                emit_counter("GuardrailBlock", dimensions={"block_type": "output_topic"})
                return SAFE_OUTPUT_MESSAGE

        return answer

    @staticmethod
    def _derive_is_multi_turn(state: AgentState) -> bool:
        """True when this turn had prior conversation history (turn 2+).

        Mirrors the Branch 1 test in ``FollowupCheckNode.__call__`` — keep the
        two in sync. ``summary`` is checked separately from the message count
        because SummarizeNode can compress ``messages`` below 2 items while the
        prior context lives on in the summary.

        ``previous_skill``/``previous_skills`` are safe to read here even though
        postprocess *writes* them: the write lands in the returned dict, so
        ``state`` still holds the PRIOR turn's value at this point.
        """
        human_msgs = [
            m for m in (state.get("messages") or [])
            if isinstance(m, HumanMessage)
        ]
        return bool(
            (state.get("previous_skill") or {}).get("skill_id")
            or state.get("previous_skills")
            or len(human_msgs) >= 2
            or state.get("summary")
        )

    @staticmethod
    def _derive_turn_count(state: AgentState, is_multi_turn: bool) -> int:
        """How many user turns this thread has seen, including the current one.

        Counts HumanMessages in ``messages``. The current turn's message is
        already present by the time postprocess runs, so turn 1 → 1. Only real
        user turns land in ``messages`` — tool_approval / clarification replies
        are control turns and never appended (see AgentState.messages).

        Caveat: SummarizeNode REPLACES ``messages`` with a compressed list once
        history crosses SUMMARIZE_THRESHOLD_TOKENS (50k), and the summary keeps
        only message IDs — not roles — so the pre-summary turns can't be
        recovered. Past that point this undercounts. The floor below keeps it
        from contradicting is_multi_turn; it does not restore the true count.
        """
        human_count = sum(
            1 for m in (state.get("messages") or [])
            if isinstance(m, HumanMessage)
        )
        count = max(human_count, 1)
        # is_multi_turn can be True while the count reads 1 — it also fires on
        # previous_skill/summary, which survive the compression that drops the
        # older HumanMessages. Floor at 2 so the two tags never disagree.
        if is_multi_turn and count < 2:
            count = 2
        return count

    @staticmethod
    def _derive_run_type(state: AgentState) -> str:
        """Classify what the turn actually DID, not what the skill was typed as.

        Returns ``tool_call``, ``knowledge_search``, ``hybrid``, or ``na``
        (the turn answered without calling a tool or retrieving anything).

        Retrieval reaches state two ways — upfront (retrieval_executor writes
        ``kendra_context``) or as an in-loop MCP call the model chose — so
        ``last_turn_tool_calls`` is split by tool name rather than counted whole.
        """
        did_knowledge = bool(state.get("kendra_context"))
        did_tool = False
        for entry in (state.get("last_turn_tool_calls") or []):
            if _is_knowledge_tool(entry.get("name", "")):
                did_knowledge = True
            else:
                did_tool = True

        if did_tool and did_knowledge:
            return "hybrid"
        if did_tool:
            return "tool_call"
        if did_knowledge:
            return "knowledge_search"
        return "na"

    @staticmethod
    def _derive_resolution_type(state: AgentState) -> str:
        """Determine session resolution type from state signals.

        Returns one of: ``resolved``, ``escalated``, ``blocked``, ``fallback``.
        ``abandoned`` is not detectable here — it requires an external timeout
        mechanism and will be set asynchronously.
        """
        # Escalation: HITL gate flagged for human review
        _raw_hitl = state.get("pending_hitl")
        pending_hitl = _raw_hitl if isinstance(_raw_hitl, dict) else {}
        if pending_hitl.get("status") == "escalation_required":
            return "escalated"

        # Guardrail blocked input
        if state.get("guardrail_status") == "blocked":
            return "blocked"

        if state.get("category_agent_unavailable") is True:
            return "escalated"

        # Skill blocked by topic filter
        if state.get("skill_blocked"):
            return "blocked"

        # No skill matched — used fallback
        router_result = state.get("router_result")
        if not isinstance(router_result, dict) or not router_result.get("skill_id"):
            return "fallback"

        # Partial success: reasoner synthesized from mixed results
        if not state.get("is_fast_path", True):
            steps = state.get("reasoning_steps") or []
            has_success = any(s.get("status") == "success" for s in steps)
            if has_success and state.get("final_answer"):
                return "resolved"

        # Any skill error (fast path or all-failed reasoner). "unauthorized" (an A2A
        # connector the user can't use) still left the request unanswered.
        skill_status = state.get("skill_status")
        if skill_status and skill_status in ("error", "timeout", "unauthorized"):
            return "escalated"

        return "resolved"

    def _extract_sources(self, state: AgentState) -> list[dict]:
        """Pull source docs from ToolMessages (e.g. Kendra results)."""
        sources: list[dict] = []
        for msg in state.get("messages", []):
            if isinstance(msg, ToolMessage):
                try:
                    data = json.loads(msg.content) if isinstance(msg.content, str) else msg.content
                    if isinstance(data, dict) and "results" in data:
                        for doc in data["results"]:
                            sources.append({
                                "title": doc.get("title", ""),
                                "uri": doc.get("uri", ""),
                                "confidence": doc.get("confidence", "MEDIUM"),
                            })
                except (json.JSONDecodeError, TypeError):
                    pass
        # Deduplicate by URI
        seen = set()
        unique: list[dict] = []
        for s in sources:
            uri = s.get("uri", "")
            if uri and uri not in seen:
                seen.add(uri)
                unique.append(s)
        return unique[:10]