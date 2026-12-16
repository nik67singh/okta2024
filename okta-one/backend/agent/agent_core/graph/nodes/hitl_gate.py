"""
HITL Gate Node - Pre-execution gate before calling MCP tools.

Responsibilities:
  1. Read tool_call(s) from the last AIMessage with tool_calls.
  2. For each tool_call: look up the per-tool hitl_rules in skill_tool_configs.
  3. Evaluate hitl_rules via `evaluate_rules` (covers always / arg_threshold /
     arg_match / arg_present / tool_pattern). Empty hitl_rules == no gating;
     to always gate, configure [{"type": "always"}] explicitly.
  4. First-gating-wins: if a tool_call gates, set pending_hitl to
     {"kind":"tool_approval", ..., "status":"awaiting", "decisions":[...], "reason":...}
     and return. Subgraph routes back through the outer graph's HumanInputNode.
  5. No tool_call gates → pending_hitl status="auto_approved", and execution
     proceeds to execute_tool.

Resume path: when this node runs again after a HITL pause resolves, the outer
graph already wrote pending_hitl["status"] in {"approved","rejected","responded"}.
We treat those as pass-through (status-driven routing in `after_hitl_gate`
takes over). interrupt() is NEVER called here — that lives in HumanInputNode.
"""
from typing import Optional

import re
import time
from observability import get_logger, ensure_request_context, emit_counter, emit_metric
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime
from pydantic import BaseModel

from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.prompt_config import PromptConfig
from agent_core.graph.state import AgentState, UserContext
from agent_core.services.human_interaction import (
    evaluate_rules,
    hash_tool_args,
    resolve_approver,
    utc_now_iso,
)
from agent_core.services.status import get_all_thinking_steps
from agent_core.services.tools.ask_user import ASK_USER_TOOL_NAME

logger = get_logger(__name__)

# The agent binds these tools. A skill does not configure them, so they never have a skill_tool_config entry.
_BUILTIN_TOOL_NAMES = frozenset({ASK_USER_TOOL_NAME})

_NOISE_PATTERN = re.compile(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'  # UUID
    r'|^https?://'                                                           # URL
    r'|^[A-Za-z0-9+/]{40,}={0,2}$',                                         # base64
    re.IGNORECASE,
)


def _summary_from_collected_data(collected_data: dict) -> str:
    """Pick the best one-liner summary from a form's collected_data.

    The longest plain string value that doesn't look like a UUID, URL, or
    base64 blob is almost always the business justification or free-text
    description the agent filled in — the real case summary.
    """
    best = ""
    for v in collected_data.values():
        if isinstance(v, str) and len(v) > len(best) and not _NOISE_PATTERN.match(v):
            best = v
    return best.strip()


async def _extract_hitl_display(tool_name: str, tool_args: dict, skill_id: str = "") -> dict[str, str]:
    """Build display fields for the HITL card via router LLM.

    Generates title, summary, and a user-facing markdown prompt for any tool
    regardless of its args shape. Falls back to heuristic extraction on error.
    """
    from langchain_core.messages import HumanMessage
    from agent_core.core.llm import get_router_llm

    result: dict[str, str] = {}

    title = tool_name.replace("_", " ").strip()
    if title:
        result["title"] = title[0].upper() + title[1:]

    _llm_start = time.time()
    try:
        import json as _json
        msg = PromptConfig.HITL_CARD_PROMPT.format(
            tool_name=tool_name,
            tool_args_json=_json.dumps(tool_args, indent=2, default=str),
        )
        llm = await get_router_llm()
        # include_raw=True keeps the raw AIMessage (and its usage_metadata)
        # alongside the parsed card — with_structured_output()'s default
        # parsed-only return discards token usage entirely.
        structured_llm = llm.with_structured_output(HitlCardDisplay, include_raw=True)
        raw_result = await structured_llm.ainvoke([HumanMessage(content=msg)])
        card = raw_result["parsed"]
        if card is None:
            raise raw_result["parsing_error"] or ValueError("HitlCardDisplay parsing failed")
        for field in ("title", "summary", "prompt"):
            val = getattr(card, field, "")
            if isinstance(val, str) and val.strip():
                result[field] = val.strip()
    except Exception as e:
        _llm_latency_ms = round((time.time() - _llm_start) * 1000)
        logger.warning(
            "_extract_hitl_display LLM call failed — using heuristic fallback",
            exc_info=True,
            event_type="llm_invocation",
            node_name="hitl_gate",
            phase="skill",
            skill_id=skill_id,
            latency_ms=_llm_latency_ms,
            tool_name=tool_name,
            **error_log_fields(e, default_code=ErrorCode.LLM_INVOCATION_FAILED),
        )
        emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "hitl_gate"})
        if isinstance(tool_args, dict):
            for source in (tool_args.get("collected_data"), tool_args.get("params")):
                if isinstance(source, dict):
                    summary = _summary_from_collected_data(source)
                    if summary:
                        result["summary"] = summary
                        break
    else:
        _llm_latency_ms = round((time.time() - _llm_start) * 1000)
        usage = getattr(raw_result["raw"], "usage_metadata", None) or {}
        logger.info(
            "HITL card display generated",
            event_type="llm_invocation",
            node_name="hitl_gate",
            phase="skill",
            skill_id=skill_id,
            latency_ms=_llm_latency_ms,
            input_tokens=usage.get("input_tokens") or usage.get("prompt_tokens"),
            output_tokens=usage.get("output_tokens") or usage.get("completion_tokens"),
            total_tokens=usage.get("total_tokens"),
            tool_name=tool_name,
        )
        emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds", dimensions={"node_name": "hitl_gate"})

    return result


class HitlCardDisplay(BaseModel):
    title: str = ""
    summary: str = ""
    prompt: str = ""


_TERMINAL_STATUSES = {"approved", "auto_approved", "rejected", "responded", "answered"}


class HitlGateNode:
    def __init__(self):
        pass

    async def __call__(
        self,
        state: AgentState,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        if runtime is None and hasattr(config, "context"):
            # Backward-compatible direct calls that passed runtime as arg #2.
            runtime = config  # type: ignore[assignment]
            config = None

        logger.debug("HitlGateNode started")
        ensure_request_context(state)

        # Locate the latest AIMessage with tool_calls.
        skill_msgs = state.get("skill_messages") or []
        last_message = None
        for msg in reversed(skill_msgs):
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                last_message = msg
                break

        # Resume path — outer graph already resolved the interrupt; pass through.
        # Defensive: only pass through when the resolved tool_call_id still
        # corresponds to a tool_call in the latest AIMessage. A stale terminal
        # status from an earlier turn must NOT short-circuit gating for a fresh
        # batch of tool_calls. If the id doesn't match (or is missing on a
        # tool_approval), fall through and re-evaluate from scratch.
        prior = state.get("pending_hitl") or {}
        if isinstance(prior, dict) and prior.get("status") in _TERMINAL_STATUSES:
            prior_id = str(prior.get("tool_call_id") or "")
            current_ids = {
                str(tc.get("id") or "")
                for tc in (getattr(last_message, "tool_calls", None) or [])
                if isinstance(tc, dict)
            } if last_message is not None else set()
            # auto_approved is a same-turn marker (no specific id) — always pass through.
            if prior.get("status") == "auto_approved" or (prior_id and prior_id in current_ids):
                logger.debug(
                    f"HitlGateNode pass-through (status={prior.get('status')!r}) — "
                    "outer graph already resolved interrupt"
                )
                return {}
            # After the entry-action refactor (subgraph routes resumes
            # straight to execute_tool, never re-entering hitl_gate), this
            # branch should be unreachable. Emit a counter so we can prove it
            # stays at zero and remove the branch in a follow-up.
            emit_counter("HitlGateStaleResume", dimensions={"status": str(prior.get("status") or "")})
            logger.warning(
                f"HitlGateNode: stale pending_hitl status={prior.get('status')!r} "
                f"tool_call_id={prior_id!r} not in current tool_calls — re-evaluating"
            )

        if last_message is None:
            logger.error("HitlGateNode: no tool call found in skill_messages", error_code=ErrorCode.UNCLASSIFIED.value)
            return {
                "pending_hitl": {
                    "kind": "tool_approval",
                    "status": "error",
                    "tool_name": "unknown",
                    "tool_args": {},
                    "tool_call_id": "",
                    "decisions": [],
                    "reason": "No tool call found in skill_messages",
                },
                "consecutive_errors": (state.get("consecutive_errors") or 0) + 1,
            }

        identity = {}
        if runtime is not None and getattr(runtime, "context", None):
            user_id = runtime.context.get("user_id")
            if user_id:
                identity["user_id"] = user_id
        approver = resolve_approver(identity)

        # First-gating-wins: walk tool_calls in order; the first that matches
        # rules sets pending_hitl=awaiting and we exit. HITL is serialized one
        # decision per turn (the plain-message resume bridge carries a single
        # decision), so any sibling calls in the same AIMessage are NOT gated
        # here — on resume, execute_mcp_tool runs/answers only the gated call and
        # emits a "deferred" ToolMessage for each sibling, which the model then
        # re-issues on the next turn and which re-gate individually.
        for tool_call in last_message.tool_calls:
            tool_name = tool_call.get("name", "")
            tool_args = tool_call.get("args", {}) or {}
            tool_call_id = tool_call.get("id", "")

            tool_cfg = self._lookup_tool_config(state, tool_call)
            tool_hitl_rules = (tool_cfg or {}).get("hitl_rules") or []

            should_gate, decisions = evaluate_rules(
                tool_hitl_rules,
                tool_name,
                tool_args,
                identity=identity,
            )

            if should_gate:
                reason = self._summarise_reason(tool_hitl_rules) or "Policy match"
                logger.info(
                    f"HITL approval required for tool={tool_name} "
                    f"decisions={decisions} reason={reason!r}"
                )
                audit_ids = self._audit_ids(config)
                logger.info(
                    "HITL gate fired",
                    event_type="hitl_audit",
                    audit_event="hitl_gate_fired",
                    actor=approver,
                    tool_name=tool_name,
                    tool_id=(tool_cfg or {}).get("tool_id", ""),
                    tool_call_id=tool_call_id,
                    tool_args_sha256=hash_tool_args(tool_args),
                    tool_args_keys=sorted(tool_args.keys()) if isinstance(tool_args, dict) else [],
                    rule=self._audit_rule_summary(tool_hitl_rules),
                    reason=reason,
                    decision="pending",
                    allowed_decisions=decisions,
                    thread_id=audit_ids["thread_id"],
                    run_id=audit_ids["run_id"],
                    session_id=state.get("session_id", ""),
                    ts=utc_now_iso(),
                )
                skill_id = (state.get("active_skill") or {}).get("skill_id", "")
                display = await _extract_hitl_display(tool_name, tool_args, skill_id=skill_id)
                # Snapshot the pre-pause reasoning trail into pending_hitl so
                # it survives the run boundary at interrupt() (the module-level
                # accumulator in status.py is keyed by run_id, which changes on
                # resume). HumanInputNode reads it back and attaches to the
                # hitl_log AI entry when the pause resolves.
                return {
                    "pending_hitl": {
                        "kind": "tool_approval",
                        "tool_name": tool_name,
                        "tool_args": tool_args,
                        "tool_id": (tool_cfg or {}).get("tool_id", ""),
                        "tool_call_id": tool_call_id,
                        "decisions": decisions,
                        "reason": reason,
                        "rule": self._audit_rule_summary(tool_hitl_rules),
                        "approver": approver,
                        "status": "awaiting",
                        "thinking_steps": get_all_thinking_steps(),
                        **display,
                    }
                }

        # No tool_call gated — auto-approve the batch.
        logger.debug("HitlGateNode auto-approved all tool_calls")
        return {
            "pending_hitl": {
                "kind": "tool_approval",
                "status": "auto_approved",
            }
        }

    @staticmethod
    def _lookup_tool_config(state: AgentState, tool_call: dict | str) -> dict | None:
        """Find the matching entry in skill_tool_configs without fuzzy matching.

        Preferred lookup is an exact ``tool_id`` match when the tool call carries
        one (future-proofing / tests). Runtime LLM tool calls normally expose only
        the bound tool name, so the fallback is exact ``tool_name``. We never match
        against server name or substrings because that can apply the wrong HITL
        policy to similarly named tools. Built-in tools (for example ``ask_user``)
        have no config entry, so they return ``None`` without a warning.
        """
        tool_configs = state.get("skill_tool_configs") or []
        if isinstance(tool_call, str):
            tool_name = tool_call
            tool_id = ""
        else:
            tool_name = tool_call.get("name", "")
            metadata = tool_call.get("metadata") or {}
            tool_id = str(
                tool_call.get("tool_id")
                or metadata.get("tool_id")
                or ""
            )
        if not tool_name:
            return None
        if tool_name in _BUILTIN_TOOL_NAMES:
            logger.debug(f"Tool '{tool_name}' is a built-in tool — no HITL config")
            return None

        if tool_id:
            by_id = {str(tc.get("tool_id") or ""): tc for tc in tool_configs if tc.get("tool_id")}
            match = by_id.get(tool_id)
            if match:
                return match
            logger.warning(
                f"Tool id '{tool_id}' for call '{tool_name}' not found in skill_tool_configs — defaulting to no HITL"
            )
            return None

        by_name: dict[str, dict] = {}
        duplicate_names: set[str] = set()
        for tc in tool_configs:
            name = tc.get("tool_name") or ""
            if not name:
                continue
            if name in by_name:
                duplicate_names.add(name)
                continue
            by_name[name] = tc

        if tool_name in duplicate_names:
            logger.warning(
                f"Tool '{tool_name}' has duplicate exact tool_name configs — defaulting to no HITL"
            )
            return None

        match = by_name.get(tool_name)
        if match:
            return match

        logger.warning(
            f"Tool '{tool_name}' not found by exact tool_name/tool_id in skill_tool_configs — defaulting to no HITL"
        )
        return None

    @staticmethod
    def _audit_ids(config: Optional[RunnableConfig]) -> dict[str, str]:
        configurable = (config or {}).get("configurable", {})
        run_id = (config or {}).get("run_id") or configurable.get("run_id") or ""
        return {
            "thread_id": str(configurable.get("thread_id") or ""),
            "run_id": str(run_id or ""),
        }

    @staticmethod
    def _audit_rule_summary(hitl_rules: list[dict]) -> dict:
        """Return a compact, non-PII rule summary for audit logs."""
        rules = []
        for idx, rule in enumerate(hitl_rules or []):
            if not isinstance(rule, dict):
                rules.append({"index": idx, "type": "invalid"})
                continue
            summary = {
                "index": idx,
                "type": rule.get("type", "unknown"),
            }
            if rule.get("reason"):
                summary["reason"] = str(rule["reason"])
            if rule.get("decisions"):
                summary["decisions"] = list(rule.get("decisions") or [])
            rules.append(summary)
        return {"rules": rules}

    @staticmethod
    def _summarise_reason(hitl_rules: list[dict]) -> str:
        """Pick a human-friendly reason from the matched rules.

        Prefers an explicit `reason` on a rule; falls back to the rule type.
        Pure heuristic — `evaluate_rules` already determined gating; this is
        for UI display only.
        """
        for rule in hitl_rules or []:
            if isinstance(rule, dict) and rule.get("reason"):
                return str(rule["reason"])
        for rule in hitl_rules or []:
            if isinstance(rule, dict) and rule.get("type"):
                return f"Rule: {rule['type']}"
        return ""
