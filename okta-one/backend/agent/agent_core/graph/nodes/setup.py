"""
Setup Node - First node in the graph.

Extracts user question, user metadata from Runtime[UserContext], loads agent config from DB,
runs input guardrails, and populates logging context.

Injected: GuardrailService, DatabaseManager
"""
import asyncio
import random
from observability import get_logger, set_request_context, emit_counter, get_diagnostic_buffer
from observability.client_context import normalize_client, normalize_traffic
import time
from typing import Optional
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime
from agent_core.graph.state import AgentState, UserContext, default_per_turn_state
from agent_core.core.guardrails import GuardrailService
from agent_core.core.database import DatabaseManager
from agent_core.services.status import push_thinking_step, reset_thinking_steps
from agent_core.utils.text import build_guardrail_context, build_user_info, normalize_content

logger = get_logger(__name__)

# Randomized filler variants — each turn picks one at random so the same phrase
# doesn't repeat every message. Semantic-weight messages (safety refusal) stay
# hardcoded below so their meaning does not drift.
# The opener sets up the team framing the rest of the trail uses ("Checking with
# Finance team…"), so it says we're finding the right *team* rather than that
# we're vaguely thinking.
_GREETING_VARIANTS = [
    "On it — let me find the right team for this.",
    "Sure. Working out which team owns this…",
    "Got it. Let me route this to the right team.",
    "Looking into it — first, which team to ask.",
    "Happy to help — let me point this to the right team.",
    "Good question. Let me get the right team on it.",
    "Let me dig in and pull in the team that knows this best.",
    "On it. Let me track down the right team for you.",
    "Let me see which team owns this one…",
    "Alright — figuring out which team has the answer.",
    "Let me chase this down with the right team.",
    "One sec — routing this to the right team.",
    "Let me look into this.",
    "Digging in — starting with which team to ask.",
    "Okay, let me find the right source for this.",
]

_POST_SAFETY_VARIANTS = [
    "All good — let me look into this for you!",
    "Everything checks out — investigating now.",
    "Cleared to proceed — starting the lookup.",
    "Alright, everything looks fine — moving ahead.",
    "Safety check passed — on to the real work.",
    "Green light — digging in now.",
    "All clear — let me get you an answer.",
    "Looks good on my end — searching now.",
    "Ready to help — one moment.",
    "Nothing flagged — let me investigate.",
]


class SetupNode:
    def __init__(self, guardrails: GuardrailService, db: DatabaseManager):
        self.guardrails = guardrails
        self.db = db

    async def __call__(
        self,
        state: AgentState,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        logger.debug("SetupNode started")

        # Reset thinking steps for this new run (prevents bleed across invocations)
        reset_thinking_steps()

        # Extract user metadata from Runtime context (user_id and ref_id are mandatory)
        if not runtime or not runtime.context:
            raise ValueError("Runtime context is required but not provided")

        user_id = runtime.context.get("user_id")
        ref_id = runtime.context.get("ref_id")

        if not user_id:
            raise ValueError("user_id is required in context but not provided")
        if not ref_id:
            import uuid
            # The api resolve-token endpoint matches this prefix
            # (AGENT_PLACEHOLDER_REF_ID_PREFIX). Change both together.
            ref_id = f"tmp-{uuid.uuid4().hex[:12]}"
            runtime.context["ref_id"] = ref_id

        user_meta = runtime.context.get("user_meta", {})

        # Build the LLM-facing identity block once at graph entry and cache it
        # on Runtime for the fresh-run fast path. The helper (from utils.text)
        # is also called on the resume path from each LLM node — Runtime is
        # per-run and not checkpointed, so the cache is empty when the graph
        # re-enters at HumanInputNode after a HITL pause. ``resolve_user_info``
        # covers that case by deriving from ``user_meta`` on demand.
        user_info = build_user_info(user_meta)
        runtime.context["user_info"] = user_info

        configurable = (config or {}).get("configurable", {})
        _raw_run_id = (config or {}).get("run_id") or configurable.get("run_id")
        run_id = str(_raw_run_id) if _raw_run_id is not None else None
        thread_id = configurable.get("thread_id")
        # Advisory log tags stamped by the run-create auth hook (auth.py) from
        # thread metadata. Normalized again here so a bad value can't reach logs.
        client = normalize_client(configurable.get("client"))
        traffic_type = normalize_traffic(configurable.get("traffic_type"))
        set_request_context(
            user_id=user_id,
            session_id=state.get("session_id") or configurable.get("session_id"),
            thread_id=configurable.get("thread_id"),
            run_id=run_id,
            agent_id=configurable.get("agent_id"),
            agent_name=None,  # resolved below
            client=client,
            traffic_type=traffic_type,
        )
        buf = get_diagnostic_buffer()
        if buf:
            buf.clear()

        # Immediate acknowledgement
        push_thinking_step("setup", random.choice(_GREETING_VARIANTS))

        # 1. Extract the user's question from the last message
        messages = state.get("messages", [])
        question = normalize_content(messages[-1].content) if messages else ""

        # 2. Read agent_name from DB (like react_agent's InitializeNode)
        agent_id = configurable.get("agent_id")
        agent_name = None
        if agent_id:
            agent_name = self.db.get_agent_name(agent_id)
            logger.debug(f"Resolved agent_name={agent_name} from agent_id={agent_id}")
        else:
            logger.debug("No agent_id in config — using default agent name")
            agent_name = "Okta One Orchestrator Agent"

        # Update logging context now that agent_name is resolved
        set_request_context(agent_name=agent_name)

        # Detect channel from input metadata (configurable or state).
        channel = (
            configurable.get("channel")
            or state.get("_channel")
            or "unknown"
        )

        logger.info("Session start",
            event_type="session_start",
            question_length=len(question),
            user_id=user_id,
            agent_id=agent_id,
            agent_name=agent_name,
        )
        emit_counter("SessionCount", dimensions={"agent_name": agent_name or "unknown"})

        _session_start_ms = time.time() * 1000

        # 3. Run input guardrails. Concatenate the prior user question with the
        # current one so bare imperatives ("create it") are judged in context by
        # the prompt-attack filter, not in isolation (reduces false blocks).
        guard_context = build_guardrail_context(messages, question)
        result = await self.guardrails.check_input(question, user_id, context=guard_context)

        if not result.passed:
            logger.warning("Input guardrail blocked",
                event_type="input_guardrail_blocked",
                reason=result.reason,
                user_id=user_id,
            )
            emit_counter("GuardrailBlock", dimensions={"block_type": "input"})
            push_thinking_step("setup", "This seems to be flagged by my safety filter.")
            return {
                "question": question,
                "agent_name": agent_name,
                "thread_id": thread_id,
                "client": client,
                "traffic_type": traffic_type,
                "guardrail_status": "blocked",
                "guardrail_reason": result.reason,
                "guardrail_block_category": result.category,
                # Reset all per-turn fields so stale state from a prior successful
                # turn (reasoning_steps, router_result, active_skill, etc.) does not
                # persist in the blocked turn's checkpoint. Mirrors the passed path.
                **default_per_turn_state(),
                "_session_start_ms": _session_start_ms,
            }
        # Use masked content if guardrail redacted PII
        masked_current: Optional[list] = None
        if result.modified_content:
            logger.info(f"Using guardrail-masked input ({len(result.modified_content)} chars)")
            question = result.modified_content
            # Keep `messages` model-safe too, so nodes that replay the transcript
            # can't hand the raw value back to an LLM. add_messages replaces by
            # id; without one it would append a second copy instead.
            if messages and getattr(messages[-1], "id", None):
                masked_current = [messages[-1].model_copy(update={"content": question})]
        # 4. Passed — reset all per-turn state via factory
        push_thinking_step("setup", random.choice(_POST_SAFETY_VARIANTS))
        update = {
            "question": question,
            "agent_name": agent_name,
            "thread_id": thread_id,
            "client": client,
            "traffic_type": traffic_type,
            "guardrail_status": "passed",
            "guardrail_reason": None,
            "guardrail_block_category": None,
            # All per-turn fields reset from a single source of truth.
            # To add a new resettable field, edit default_per_turn_state() in state.py.
            **default_per_turn_state(),
            "_session_start_ms": _session_start_ms,
            "_channel": channel,
        }
        # Explicit branch, not a spread: were default_per_turn_state() ever to grow
        # a `messages` key, dict ordering would silently pick the winner.
        if masked_current is not None:
            update["messages"] = masked_current
        return update
