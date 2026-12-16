"""
Graph Builder - Outer orchestrator graph with Reasoner + skill execution subgraph.

Architecture: Two-level graph
  OUTER GRAPH (this file):
    setup → summarize → followup_check → [followup | direct | intent_check] → ... → postprocess → END
  INNER SUBGRAPH (skill_subgraph.py):
    load_skill → retrieval/model_node ⟲ hitl_gate → execute_tool → collect_result → END

Paths:
  Turn 1 (first message):
    START → setup → summarize (pass-through) → followup_check (pass-through) → intent_check → ...
  Turn 2+ follow-up:
    START → setup → summarize → followup_check → skill_execution (reuse previous skill) → postprocess → END
  Turn 2+ direct:
    START → setup → summarize → followup_check → fallback (Nova Micro) → postprocess → END
  Turn 2+ unrelated:
    START → setup → summarize → followup_check → intent_check → ...
  Fast path (high-confidence single skill):
    ... → intent_check → skill_execution (subgraph) → postprocess → END
  Reasoner path (parallel, N skills per step via Send):
    ... → reasoner_think → [Send(skill_execution)×N] → (fan-in) → reasoner_think → ...

Summarize:
  Uses langmem asummarize_messages to compress long conversation history.
  Under token threshold → pass-through (no LLM call, zero cost).
  Over threshold → Nova Micro summarization (~$0.001/turn).

HITL: pause point lives in HumanInputNode in the outer graph. The subgraph
exits cleanly when ``pending_hitl["status"] == "awaiting"``; ``after_human_input``
sets ``subgraph_entry_action="resume"`` so the next subgraph entry skips
``load_skill`` and re-enters at ``execute_tool`` (preserving the gated AIMessage).
"""
import os
from typing import Optional

import langsmith as ls
from langchain_core.callbacks.manager import AsyncCallbackManager
from langchain_core.runnables.config import var_child_runnable_config
from langchain_core.tracers.langchain import LangChainTracer

from observability import get_logger
from observability.client_context import normalize_traffic

logger = get_logger(__name__)
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END
from langgraph.runtime import Runtime
from langgraph.types import Send

from agent_core.graph.state import AgentState, OutputState, UserContext, _CLEAR
from agent_core.core.tracing import TracingProjectRouter
from agent_core.services.category_agent_token_client import CategoryAgentUnavailableError

def _isolate_trace(config: dict, project: Optional[str]) -> dict:
    """Detach ``config`` from the parent trace; attach a new root tracer for ``project``.

    ``project=None`` leaves the run untraced.
    """
    cb = config.get("callbacks")
    handlers = list(getattr(cb, "handlers", None) or (cb if isinstance(cb, list) else []))
    inheritable = list(getattr(cb, "inheritable_handlers", None) or (cb if isinstance(cb, list) else []))
    handlers = [h for h in handlers if not isinstance(h, LangChainTracer)]
    inheritable = [h for h in inheritable if not isinstance(h, LangChainTracer)]
    if project:
        tracer = LangChainTracer(project_name=project)
        handlers.append(tracer)
        inheritable.append(tracer)
    manager = AsyncCallbackManager(handlers=handlers, inheritable_handlers=inheritable, parent_run_id=None)
    return {**config, "callbacks": manager}


def _attach_run_id(result: dict, run_id: Optional[str]) -> dict:
    """Stamp the LangGraph Platform run id onto the turn's AIMessage.

    Feedback (api/.../routers/langgraph.py submit_feedback) reads this back
    out of response_metadata to correlate a feedback submission with the
    run that produced it.
    """
    messages = result.get("messages")
    if messages and isinstance(run_id, str) and run_id:
        msg = messages[0]
        meta = dict(getattr(msg, "response_metadata", None) or {})
        meta["run_id"] = run_id
        msg.response_metadata = meta
    return result


from agent_core.graph.nodes.setup import SetupNode
from agent_core.graph.nodes.summarize import SummarizeNode
from agent_core.graph.nodes.followup_check import FollowupCheckNode
from agent_core.graph.nodes.intent_check import IntentCheckNode
from agent_core.graph.nodes.reasoner import ReasonerThinkNode
from agent_core.graph.nodes.fallback import FallbackNode
from agent_core.graph.nodes.human_input import HumanInputNode
from agent_core.graph.nodes.postprocess import PostprocessNode
from agent_core.graph.skill_subgraph import build_skill_execution_subgraph
from agent_core.utils.text import sanitize_skill_name


# ── Routing Functions ──────────────────────────────────────────────────────────
# Pure functions - no services needed, only read state

def after_setup(state: AgentState) -> str:
    """Route to postprocess (blocked) or summarize (passed)."""
    if state.get("guardrail_status") == "blocked":
        return "postprocess"
    return "summarize"


def after_followup_check(state: AgentState) -> str:
    """
    Route on the follow-up resolver's `handling` axis:
      - pending_hitl awaiting (clarification)  → human_input (pause + ask)
      - handling == "escalate"                 → fallback (canned escalation message)
      - handling == "direct"                   → fallback (LLM answers; conversation_only)
      - handling == "clarify"                  → human_input (pause + ask)
      - handling == "route" / None (default)   → intent_check (normal routing)
    """
    # Clarification pause FIRST: ambiguity (turn 1 / unrelated) and the
    # dissatisfaction "clarify" handling both set pending_hitl awaiting and must
    # reach human_input before the handling branches.
    pending = state.get("pending_hitl") or {}
    if isinstance(pending, dict) and pending.get("status") == "awaiting":
        return "human_input"

    handling = state.get("handling")
    if handling == "escalate":
        return "fallback"
    if handling == "direct":
        return "fallback"
    if handling == "clarify":
        return "human_input"
    return "intent_check"


def after_intent_check(state: AgentState) -> str:
    """
    Routing after intent_check:
      - pending_hitl awaiting (clarification) → human_input (pause + ask)
      - high-confidence single skill          → skill_execution (fast path)
      - ambiguous / multi-step                → reasoner_think
      - nothing matched                       → fallback
    """
    # Clarification check FIRST: a clarify pause also sets router_result=None, so
    # this must precede the None→fallback branch below.
    pending = state.get("pending_hitl") or {}
    if isinstance(pending, dict) and pending.get("status") == "awaiting":
        return "human_input"
    if state.get("is_fast_path"):
        return "skill_execution"
    if state.get("router_result"):
        return "reasoner_think"
    return "fallback"


def after_skill_execution(state: AgentState) -> str:
    """
    After the subgraph finishes executing one skill:
      - pending_hitl awaiting → human_input (pause for operator decision)
      - fast path             → postprocess (done)
      - reasoner path         → reasoner_think (collect_result already merged
                                its entry into reasoning_steps; reasoner_think
                                drains the queue or invokes the LLM next)
    """
    pending = state.get("pending_hitl") or {}
    if isinstance(pending, dict) and pending.get("status") == "awaiting":
        return "human_input"
    if state.get("category_agent_unavailable") is True:
        return "postprocess"
    if state.get("is_fast_path"):
        return "postprocess"
    return "reasoner_think"


def after_human_input(state: AgentState) -> dict | str:
    """Route after human_input resolves an interrupt:
      - tool_approval / ask_user (terminal status WITH a tool_call_id) →
        skill_execution (re-enter the subgraph to apply approve/reject/respond/
        answer). ``HumanInputNode``'s tool-bound handlers have already stamped
        ``subgraph_entry_action="resume"`` upstream of this routing function,
        so the subgraph's ``entry_action_router`` skips load_skill and
        re-enters at execute_tool, preserving the gated AIMessage.
      - answer to a Reasoner ask_user blocked by the input guardrail → postprocess
      - ask_user raised by the Reasoner (asked_by == "reasoner") → reasoner_think
        (the Reasoner reads the answer from ``messages`` and picks the skill)
      - clarification (pending_hitl cleared, no tool_call_id) → followup_check
        (classify the reply IN CONTEXT, then route on the resolver's verdict,
        same run)

    The clarification branch keys off ``clarification_context`` rather than the
    HITL kind because ``HumanInputNode`` returns ``pending_hitl: _CLEAR`` in the
    same super-step, so the record is already gone by the time this reads state.

    Sending clarification replies to followup_check instead of straight to
    intent_check is what makes a reply get CLASSIFIED: it produces `relation`
    (superseding the old ``is_topic_change`` guess) and `resolved_request`
    (superseding the old string concatenation), and it restores the turn-1
    ``is_ambiguous`` handling that a reply skipping this node never reached.
    """
    # A blocked Reasoner answer ends the turn: no Reasoner or skill call sees it.
    if state.get("guardrail_status") == "blocked":
        return "postprocess"
    pending = state.get("pending_hitl") or {}
    # A Reasoner-level ask_user has a tool_call_id too, but no skill is running
    # yet: the answer goes back to the Reasoner, which then picks the skill.
    if (
        isinstance(pending, dict)
        and pending.get("asked_by") == "reasoner"
        and pending.get("status") in {"answered", "rejected"}
    ):
        return "reasoner_think"
    if (
        isinstance(pending, dict)
        and (pending.get("tool_call_id") or (pending.get("kind") == "a2a_input" and pending.get("a2a_task_id")))
        and pending.get("status") in {"approved", "auto_approved", "rejected", "responded", "answered"}
    ):
        return "skill_execution"
    if state.get("clarification_context"):
        return "followup_check"
    # Defensive default: an unrecognised kind that cleared its record still makes
    # forward progress rather than dead-ending.
    return "intent_check"


def after_reasoner_think(state: AgentState) -> list | str:
    """
    Fan-out via Send for parallel skill execution.

    Routes to ``human_input`` when the Reasoner paused to ask the user which skill
    they mean. Otherwise reads ``_reasoner_dispatch_head`` (the transient dispatch head set by
    ``ReasonerThinkNode`` on the same turn) and Sends one branch per entry.
    """
    # A Reasoner ask_user pause dispatches nothing: pause first, then come back.
    pending = state.get("pending_hitl") or {}
    if isinstance(pending, dict) and pending.get("status") == "awaiting":
        return "human_input"

    # final_answer is the authoritative "done" signal — the dispatch head
    # might still hold leftovers from a prior batch in the (rare) edge case
    # where the reasoner short-circuits to a synthesis answer.
    if state.get("final_answer"):
        return "postprocess"

    head = state.get("_reasoner_dispatch_head") or []
    if head:
        sends = []
        for skill_call in head:
            skill_name = skill_call["router_result"].get("skill_name", "unknown")
            sends.append(Send("skill_execution", {
                **state,
                # Branch-specific overrides: which skill to run, its tool call,
                # and the step_id that anchors this branch's eventual entry in
                # reasoning_steps.
                "router_result":          skill_call["router_result"],
                "_reasoner_tool_call":    skill_call["tool_call_info"],
                "_reasoner_skill_query":  skill_call["query"],
                "_reasoner_kendra_queries": skill_call.get("kendra_queries") or [],
                "_reasoner_step_id":      skill_call.get("step_id", ""),
                # Parallel path flag — subgraph uses this to route output channel.
                "is_fast_path":           False,
                # Per-branch thinking-step UI message ID — prevents parallel branches
                # from overwriting each other's thinking card on the client.
                "_thinking_message_id": f"agent-thinking-{sanitize_skill_name(skill_name)}",
                # Fresh entry — every Send is a new dispatch, never a resume.
                "subgraph_entry_action": "fresh",
                # HITL pendings never cross into a new branch.
                "pending_hitl": _CLEAR,
                # Dispatch head is consumed; clear it so the next reasoner_think
                # round trip cannot accidentally re-dispatch.
                "_reasoner_dispatch_head": None,
            }))
        return sends
    return "postprocess"


class GraphBuilder:
    """
    Receives the ServiceContainer and builds the compiled StateGraph.

    Outer graph nodes:
      - setup            (input guardrails)
      - followup_check   (turn 2+ classification: followup / unrelated / direct)
      - intent_check     (fast-path vs reasoner vs fallback)
      - skill_execution  (compiled subgraph — executes one skill end-to-end)
      - reasoner_think   (outer ReAct: drain queue / invoke LLM / fan out)
      - fallback         (no skill matched or direct — uses Nova Micro)
      - postprocess      (output guardrails, finalize response)
    """

    def __init__(self, container):
        # ── Outer graph nodes ──────────────────────────────
        self.setup            = SetupNode(guardrails=container.guardrails, db=container.db)
        self.summarize        = SummarizeNode()
        self.followup_check   = FollowupCheckNode()
        self.intent_check     = IntentCheckNode(registry=container.registry, router=container.router)
        self.reasoner_think   = ReasonerThinkNode()
        self.fallback         = FallbackNode(loader=container.loader)
        self.human_input      = HumanInputNode(guardrails=container.guardrails)
        self.postprocess      = PostprocessNode(
            guardrails=container.guardrails,
            prompts=container.prompt_service,
        )

        # ── Inner subgraph (compiled, added as a node) ─────
        self.skill_subgraph   = build_skill_execution_subgraph(container)

        # ── Trace routing ──────────────────────────────────
        # Decides which LangSmith project each skill subgraph trace goes to
        # (``Okta_one_{category_name}``). See _skill_execution below and
        # agent_core/core/tracing.py.
        self.tracing_router   = TracingProjectRouter()
        self.category_token_client = container.category_token_client

    @staticmethod
    def _turn_traffic_type(state: AgentState, config: Optional[RunnableConfig]) -> str:
        """The run's traffic type for trace routing.

        The run config is authoritative: the run-create hook (auth.py) sets it
        per run from the current request, so it is right for an /eval call on a
        thread created as organic. State is only the fallback, because it holds
        the value SetupNode saw on an earlier run, and a resumed run skips
        SetupNode, so state can be stale.
        """
        configurable = (config or {}).get("configurable") or {}
        return normalize_traffic(configurable.get("traffic_type") or state.get("traffic_type"))

    def _skill_subgraph_config(self, config: Optional[RunnableConfig], state: AgentState) -> dict:
        """Tag the skill subgraph run so it's findable in LangSmith.

        Preserves callbacks/configurable (streaming, __access_token, thread_id)
        and only adds run_name/tags/metadata.
        """
        rr = state.get("router_result") or {}
        skill_name = rr.get("skill_name") or "skill"
        cfg = dict(config or {})
        tags = list(cfg.get("tags") or [])
        tag = f"skill:{sanitize_skill_name(skill_name)}"
        if tag not in tags:
            tags.append(tag)
        cfg["tags"] = tags
        metadata = dict(cfg.get("metadata") or {})
        if state.get("session_id"):
            metadata.setdefault("session_id", state.get("session_id"))
        metadata.setdefault("skill_name", skill_name)
        cfg["metadata"] = metadata
        cfg["run_name"] = "skill_execution"
        return cfg

    # ── Skill execution (the skill subgraph is its own trace) ──────────────
    # The platform traces the whole turn into the main project. A trace's
    # project is fixed when its root run is created, so the skill subgraph is
    # detached from that trace and run as a separate root in the project routed
    # for its category. The main trace keeps only the ``skill_execution`` node.
    # DISABLE_SELF_MANAGED_TRACING=true keeps the subgraph inside the main trace.

    async def _skill_execution(self, state: AgentState, config: Optional[RunnableConfig] = None) -> dict:
        sub_config = self._skill_subgraph_config(config, state)

        if self.category_token_client.enabled:
            router_result = state.get("router_result") or {}
            category_name = str(router_result.get("category_name") or "").strip()
            configurable = dict(sub_config.get("configurable") or {})
            user_access_token = configurable.get("__access_token")
            try:
                if not category_name:
                    raise CategoryAgentUnavailableError("requested", "selected skill has no category")
                if not isinstance(user_access_token, str) or not user_access_token:
                    raise CategoryAgentUnavailableError(category_name, "user bearer token is missing")
                category_token = await self.category_token_client.get_category_token(
                    category_name=category_name,
                    user_access_token=user_access_token,
                )
            except CategoryAgentUnavailableError as exc:
                logger.warning(
                    "Category agent unavailable; returning graceful response",
                    category_name=exc.category_name,
                    reason=exc.reason,
                )
                return {
                    "category_agent_unavailable": True,
                    "final_answer": (
                        f"I seem to be facing a temporary access issue with the {exc.category_name} agent. "
                        "Please check back after some time!"
                    ),
                }
            configurable["__category_access_token"] = category_token
            sub_config = dict(sub_config)
            sub_config["configurable"] = configurable

        # Kill switch: keep the subgraph inside the turn's single trace.
        if os.getenv("DISABLE_SELF_MANAGED_TRACING", "").lower() == "true":
            return await self.skill_subgraph.ainvoke(state, sub_config)

        category_name = (state.get("router_result") or {}).get("category_name")
        decision = self.tracing_router.route_by_traffic(
            self.tracing_router.decide(category_name),
            self._turn_traffic_type(state, config),
        )

        project = decision.project if decision.enabled else None
        logger.info(
            "Skill subgraph trace isolated",
            event_type="skill_trace_isolated",
            target_project=project,
            traced=decision.enabled,
            category_name=category_name,
        )
        sub_config = _isolate_trace(sub_config, project)
        token = var_child_runnable_config.set(None)
        try:
            with ls.tracing_context(parent=False, enabled=decision.enabled, project_name=project):
                return await self.skill_subgraph.ainvoke(state, sub_config)
        finally:
            var_child_runnable_config.reset(token)

    # ── Postprocess ─────────────────────────────────────────────────────────

    async def _postprocess(
        self,
        state: AgentState,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        run_id = ((config or {}).get("configurable") or {}).get("run_id")
        result = await self.postprocess(state, config, runtime)
        return _attach_run_id(result, run_id)

    def build(self) -> StateGraph:
        # Initialize StateGraph with context_schema for Runtime[UserContext] access in nodes.
        # output_schema limits what invoke()/stream() exposes to callers — internal
        # working fields (skill_messages, reasoning_steps, etc.) stay private.
        graph = StateGraph(state_schema=AgentState, output_schema=OutputState, context_schema=UserContext)

        # ── Nodes ─────────────────────────────────────────────────
        graph.add_node("setup",            self.setup)
        graph.add_node("summarize",        self.summarize)
        graph.add_node("followup_check",   self.followup_check)
        graph.add_node("intent_check",     self.intent_check)
        graph.add_node("skill_execution",  self._skill_execution)
        graph.add_node("reasoner_think",   self.reasoner_think)
        graph.add_node("fallback",         self.fallback)
        graph.add_node("human_input",      self.human_input)
        graph.add_node("postprocess",      self._postprocess)

        # ── Edges ─────────────────────────────────────────────────
        graph.add_edge(START, "setup")

        graph.add_conditional_edges("setup", after_setup, {
            "summarize":  "summarize",
            "postprocess":    "postprocess",
        })

        graph.add_edge("summarize", "followup_check")

        graph.add_conditional_edges("followup_check", after_followup_check, {
            "skill_execution": "skill_execution",
            "fallback":        "fallback",
            "intent_check":    "intent_check",
            "human_input":     "human_input",
        })

        graph.add_conditional_edges("intent_check", after_intent_check, {
            "skill_execution": "skill_execution",
            "reasoner_think":  "reasoner_think",
            "fallback":        "fallback",
            "human_input":     "human_input",
        })

        # skill_execution → human_input (HITL pause), postprocess (fast path),
        # or reasoner_think (reasoner path)
        graph.add_conditional_edges("skill_execution", after_skill_execution, {
            "postprocess":    "postprocess",
            "reasoner_think": "reasoner_think",
            "human_input":    "human_input",
        })

        # human_input handlers stamp ``subgraph_entry_action="resume"`` on the
        # record for tool-bound kinds (tool_approval / ask_user); clarification
        # resumes leave it at the default ``"fresh"`` so intent_check is
        # unaffected.
        graph.add_conditional_edges("human_input", after_human_input, {
            "skill_execution": "skill_execution",
            "followup_check":  "followup_check",
            "intent_check":    "intent_check",
            "reasoner_think":  "reasoner_think",
            "postprocess":     "postprocess",
        })

        # reasoner_think → parallel Send fan-out or postprocess
        graph.add_conditional_edges(
            "reasoner_think",
            after_reasoner_think,
            ["skill_execution", "postprocess", "human_input"],  # all possible Send targets
        )


        graph.add_edge("fallback",    "postprocess")
        graph.add_edge("postprocess", END)

        # No interrupt_before here — subgraph owns it
        return graph.compile()
