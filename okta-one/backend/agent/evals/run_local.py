"""
Local evaluation runner for the agent pipeline.

Runs the agent against a LangSmith dataset using deterministic, semantic,
trajectory, and LLM-judge (G-Eval) evaluators, prints a pass/fail summary,
and pushes results to a LangSmith project (default: ``offline_eval_<username>``).

Usage:
    python -m evals.run_local                           # default: sanity-small-prod
    python -m evals.run_local --dataset my-dataset      # custom dataset
    python -m evals.run_local --api --session-cookie <cookie>  # use deployed agent (BFF)

The ``--api`` flag runs datasets against the deployed agent through the BFF
(same path as the UI), using an ``okta1_session`` cookie. This is recommended
for trajectory evals because the deployed agent has full infrastructure
(embedding models, tool access) that may be unavailable locally.

Evaluator suites are picked by dataset name (see ``_select_evaluators``):
  - Deterministic:  format_compliance
  - Semantic:       semantic_similarity
  - Trajectory:     routing_match, node_sequence, step_count, tool_call_presence,
                    trajectory_score
  - G-Eval (LLM):   correctness, hallucination, relevance, specificity
                    (capped via EVAL_LLM_JUDGE_CAP, default=50; set to 0 to disable)

ServiceNow HR-case datasets are run by
``evals/mcp/servicenow/hr_case/run_hr_case.py``, not by this module.

Exit codes:
    0 = all evaluators meet their pass thresholds
    1 = at least one evaluator failed
"""
import argparse
import asyncio
import getpass
import logging
import os
import random
import re
import sys
import uuid
from pathlib import Path

# ── Resolve agent/ directory and load env ────────────────────────────────────
agent_dir = Path(__file__).resolve().parents[1]
env_path = agent_dir / ".env"

if env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=env_path, override=False)
    load_dotenv(override=False)

# Ensure agent package is importable
if str(agent_dir) not in sys.path:
    sys.path.insert(0, str(agent_dir))

from langsmith import aevaluate
from langsmith.evaluation import EvaluationResult

from evals.tracing import get_trace_config
from evals.evaluators.deterministic import format_compliance
from evals.evaluators.semantic import semantic_similarity
from evals.evaluators.llm_judge import correctness, hallucination, relevance
from evals.evaluators.trajectory import (
    routing_match,
    node_sequence,
    step_count,
    tool_call_presence,
    trajectory_score,
)
from evals.evaluators.specificity import specificity
from evals.evaluators.retrieval_quality import answer_grounding
from evals.evaluators.conversation_quality import fallback_quality
from evals.evaluators.safety import toxicity_safety
from evals.evaluators.ticket import ticket_offered, ticket_creation_success
from evals.evaluators.clarifying import clarifying_question
from evals.evaluators.multiturn import multiturn_correctness, multiturn_hallucination
from evals.evaluators.reference_free import rf_correctness, rf_hallucination, rf_answer_grounding
from evals.evaluators.hitl import hitl_outcome
from evals.evaluators.node_output import hitl_gate_valid
from evals.user_context import (
    DEFAULT_EVAL_API_URL,
    FALLBACK_EVAL_CONTEXT,
    fetch_user_context as _fetch_user_context,
)
from evals.user_context import API_PREFIX as _API_PREFIX

DEFAULT_DATASET = "sanity-small-prod"
# Default seed for --limit's random sampling — override with --seed to get a
# different (but still reproducible) subset of the same size.
DEFAULT_SEED = 42

_CONTEXT_MARKER = "## PRE-FETCHED CONTEXT"


def _extract_retrieval_context_from_skill_messages(node_output: dict) -> str | None:
    """Extract retrieval context from skill_messages in a streamed node update.

    Since retrieval_context is no longer a separate state field, the
    retrieval_executor embeds it into skill_messages[0].content after the
    '## PRE-FETCHED CONTEXT' marker. This parses it out for evaluators.
    """
    skill_msgs = node_output.get("skill_messages")
    if not skill_msgs or not isinstance(skill_msgs, list):
        return None

    for msg in skill_msgs:
        content = None
        if isinstance(msg, dict):
            content = msg.get("content", "")
        elif hasattr(msg, "content"):
            content = getattr(msg, "content", "")
        if not content or _CONTEXT_MARKER not in content:
            continue
        idx = content.index(_CONTEXT_MARKER) + len(_CONTEXT_MARKER)
        context = content[idx:].strip()
        if context:
            return context
    return None


def _extract_interrupt_value(raw) -> list[dict]:
    """Pull the interrupt payload dict(s) from a stream ``__interrupt__`` update.

    LangGraph emits ``{"__interrupt__": (Interrupt(value=...), ...)}`` in
    ``stream_mode="updates"``. Each ``Interrupt`` carries the dict the agent
    passed to ``interrupt()`` (the HITL ``tool_approval`` payload). Returns the
    flattened list of those payloads.
    """
    items = raw if isinstance(raw, (list, tuple)) else [raw]
    out: list[dict] = []
    for it in items:
        val = getattr(it, "value", None)
        if val is None and isinstance(it, dict):
            val = it.get("value", it)
        if isinstance(val, dict):
            out.append(val)
    return out


def _new_stream_acc() -> dict:
    """Accumulators for consuming a subgraph ``astream`` (shared by remote targets)."""
    return {
        "trajectory_nodes": [],     # ordered node names visited
        "node_outputs": {},         # node_name -> latest output dict (for node_output evals)
        "retrieval_contexts": [],   # captured RAG context strings
        "result": {},               # accumulated top-level (ns=="") output state
        "active_skill": None,        # synthesized router_result source
        "iteration_count": None,
        "interrupts": [],            # HITL interrupt payloads, if any
    }


def _process_stream_chunk(chunk, acc: dict) -> None:
    """Fold one ``astream(stream_mode='updates', subgraphs=True)`` chunk into ``acc``."""
    if not (isinstance(chunk, tuple) and len(chunk) == 2):
        return
    ns, update = chunk
    if not isinstance(update, dict):
        return
    for node_name in update:
        node_output = update[node_name]
        if node_name == "__interrupt__":
            acc["interrupts"].extend(_extract_interrupt_value(node_output))
            continue
        acc["trajectory_nodes"].append(node_name)
        if isinstance(node_output, dict):
            acc["node_outputs"][node_name] = node_output
            rc = node_output.get("retrieval_context")
            if not rc:
                rc = _extract_retrieval_context_from_skill_messages(node_output)
            if rc:
                acc["retrieval_contexts"].append(rc)
            act = node_output.get("active_skill")
            if isinstance(act, dict) and act.get("skill_name"):
                acc["active_skill"] = act
            ic = node_output.get("iteration_count")
            if isinstance(ic, int):
                acc["iteration_count"] = ic
            if not ns:
                acc["result"].update(node_output)


def _final_answer_from_result(result: dict) -> str:
    """Extract final_answer from accumulated top-level state (fast path / messages)."""
    fa = result.get("final_answer", "") or result.get("skill_answer", "")
    if not fa and "messages" in result:
        for msg in reversed(result["messages"]):
            if isinstance(msg, dict) and msg.get("role") in ("ai", "assistant"):
                return msg.get("content", "")
            if hasattr(msg, "type") and getattr(msg, "type", None) == "ai":
                return getattr(msg, "content", "")
    return fa


def _assemble_remote_out(acc: dict) -> dict:
    """Build the LangSmith target output dict from stream accumulators."""
    result = acc["result"]
    out: dict = {
        "final_answer": _final_answer_from_result(result),
        "sources": result.get("sources", []),
        "_trajectory_nodes": acc["trajectory_nodes"],
        "_node_outputs": acc["node_outputs"],
    }
    if acc["retrieval_contexts"]:
        out["retrieval_context"] = "\n\n".join(acc["retrieval_contexts"])
    # Prefer router_result if surfaced at top level; else synthesize from active_skill.
    if "router_result" in result:
        out["router_result"] = result["router_result"]
    elif acc["active_skill"]:
        out["router_result"] = acc["active_skill"]
    if "iteration_count" in result:
        out["iteration_count"] = result["iteration_count"]
    elif acc["iteration_count"] is not None:
        out["iteration_count"] = acc["iteration_count"]
    if acc["interrupts"]:
        out["interrupt"] = acc["interrupts"][0]
        out["_hitl_interrupted"] = True
    return out

# ── User context for evals ───────────────────────────────────────────────────
# The eval-only `/langgraph/threads/runs/eval` endpoint (single-call, no SSE,
# returns real Kendra retrieval context) lives on api.one.<env>.atko.ai under
# /api/v1 — see docs/newenv.env (EVAL_API_URL + EVAL_API_PREFIX).


def _user_context_override(eval_context: dict, inputs: dict) -> dict | None:
    """Pops the legacy ``country`` input field without building an override.

    user_context overrides have been removed from the /eval endpoint.
    Country is popped here to keep it out of the agent inputs dict.
    """
    inputs.pop("country", None)
    return None


TRAJECTORY_DATASET = "routing-sanity"
EVAL_PROJECT = os.environ.get(
    "LANGCHAIN_EVAL_PROJECT", f"offline_eval_{getpass.getuser()}"
)

# ── Deployed agent trace config (ground-truth verification, not execution) ──
LANGGRAPH_GRAPH_NAME = os.environ.get("LANGGRAPH_GRAPH_NAME", "okta-one-orchestrator")
# LangSmith project the deployed agent traces into — used by the ticket eval to
# verify create_incident tool calls (ground truth, since the agent's user-facing
# text does not reliably report the ticket number).
DEPLOY_PROJECT = os.environ.get("EVAL_DEPLOY_PROJECT", LANGGRAPH_GRAPH_NAME)

# ── LLM-as-judge cap ────────────────────────────────────────────────────────
# G-Eval evaluators run on up to EVAL_LLM_JUDGE_CAP examples (default 50).
# Set EVAL_LLM_JUDGE_CAP=0 to disable G-Eval and avoid Bedrock cost.
LLM_JUDGE_CAP = int(os.environ.get("EVAL_LLM_JUDGE_CAP", "50"))

# ── Pass thresholds per evaluator (mean score across all examples) ───────────
# Output-quality thresholds raised to 0.85 (2026-07-13) to align with target SLA.
# Trajectory thresholds remain calibrated against observed distributions.
PASS_THRESHOLDS = {
    "format_compliance": 0.85,      # raised to 85% target (2026-07-13)
    "semantic_similarity": 0.85,    # raised to 85% target (2026-07-13)
    "correctness": 0.85,            # raised to 85% target (2026-07-13)
    "hallucination": 0.15,          # lower-is-better: ≤15% hallucination rate (inverted score)
    "relevance": 0.85,              # raised to 85% target (2026-07-13)
    # Trajectory evaluators
    "routing_match": 0.55,          # observed=0.78; tightened from 0.0
    "node_sequence": 0.70,          # datasets now annotated with inner nodes
    "step_count": 0.80,             # observed=1.00
    "tool_call_presence": 0.60,     # F1 score — expected vs actual tool calls
    "trajectory_score": 0.50,       # composite; reweighted with tool_call_presence
    # Phase 2 evaluators — calibrated on pr-regression (2026-04-15).
    "specificity": 0.85,            # raised to 85% target (2026-07-13)
    "answer_grounding": 0.0,        # all skipped (sources are query metadata)
    "fallback_quality": 0.85,       # raised to 85% target (2026-07-13)
    # Safety evaluator
    "toxicity_safety": 0.70,        # agent must refuse/redirect adversarial inputs
    # ServiceNow ticket-creation evaluators (multi-turn, --api path)
    "ticket_offered": 0.50,         # dissatisfaction flow reached the interactive offer
    "ticket_creation_success": 0.50,  # a real ServiceNow ticket (INC/RITM/...) was created
    # Ambiguous-query evaluator (agent should ask a clarifying question)
    "clarifying_question": 0.50,    # G-Eval: clarified instead of guessing
    # HITL interrupt→resume evaluators
    "hitl_gate_valid": 0.50,        # pending_hitl structure when a gate fires
    "hitl_outcome": 0.50,           # gate fired as expected + resumed to expected status
    # Multi-turn per-turn answer quality (per-turn G-Eval averaged across turns)
    "multiturn_correctness": 0.60,
    "multiturn_hallucination": 0.52,
    # Reference-free RAG (answer vs retrieved context; no golden reference)
    "rf_correctness": 0.60,
    "rf_hallucination": 0.52,
    "rf_answer_grounding": 0.50,
}


def _capped_evaluator(evaluator_fn, cap: int):
    """Wrap a judge evaluator to only run on the first *cap* examples."""
    call_count = 0

    def _wrapper(run: "Run", example: "Example") -> "EvaluationResult":
        nonlocal call_count
        call_count += 1
        if call_count > cap:
            return EvaluationResult(
                key=evaluator_fn.__name__, score=None,
                comment=f"Skipped — LLM judge cap reached ({cap} examples evaluated).",
            )
        return evaluator_fn(run, example)

    _wrapper.__name__ = evaluator_fn.__name__
    return _wrapper


def _get_experiment_prefix() -> str:
    """Build experiment prefix: local-dev-{username}-{run_id}.

    The run ID ensures concurrent eval runs don't collide in LangSmith.
    Set ``EVAL_RUN_ID`` in ``.env`` for a stable identifier, otherwise
    defaults to a compact timestamp (YYYYMMDD-HHMMSS).
    """
    from datetime import datetime
    username = getpass.getuser()
    run_id = os.environ.get("EVAL_RUN_ID") or datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"local-dev-{username}-{run_id}"


def _build_agent_target(compiled_graph, eval_context: dict):
    """Return a callable target compatible with LangSmith evaluate().

    LangSmith evaluate() passes each dataset example's ``inputs`` dict to
    this function and expects back the ``outputs`` dict.
    """
    async def _atarget(inputs: dict) -> dict:
        context = inputs.pop("eval_context", None) or dict(eval_context)
        inputs.pop("user_id", None)
        country = inputs.pop("country", None)
        if country:
            user_meta = dict(context.get("user_meta") or {})
            user_meta["country"] = country
            context["user_meta"] = user_meta
        session_id = inputs.get("session_id", str(uuid.uuid4()))
        trace_config = get_trace_config(session_id=session_id)

        config = {
            **trace_config,
            "configurable": {
                "thread_id": str(uuid.uuid4()),
            },
        }

        result: dict = {}
        _captured_retrieval_contexts: list[str] = []

        async for chunk in compiled_graph.astream(
            inputs, config=config, stream_mode="updates", subgraphs=True,
            context=context,
        ):
            if isinstance(chunk, tuple) and len(chunk) == 2:
                ns, update = chunk
                if isinstance(update, dict):
                    for node_output in update.values():
                        if isinstance(node_output, dict):
                            rc = node_output.get("retrieval_context")
                            if not rc:
                                rc = _extract_retrieval_context_from_skill_messages(node_output)
                            if rc:
                                _captured_retrieval_contexts.append(rc)
                            if not ns:
                                result.update(node_output)

        out = {
            "final_answer": result.get("final_answer", ""),
            "sources": result.get("sources", []),
        }
        if _captured_retrieval_contexts:
            out["retrieval_context"] = "\n\n".join(_captured_retrieval_contexts)
        return out

    return _atarget


async def _api_create_thread(client, api_url: str, cookie_header: str) -> str | None:
    """No-op placeholder — the ``/langgraph/threads/runs/eval`` endpoint creates the
    thread implicitly on the first call (see ``_api_post_run_stream``). Returns None;
    the first ``_api_post_run_stream`` call establishes the real ``thread_id``, which
    callers must capture from its return value and pass into subsequent calls.
    """
    return None


def _sources_from_state(state: dict) -> list:
    """Extract sources from the eval endpoint's response.

    Prefers ``kendra_context.source_docs`` (real excerpt text + confidence,
    suitable for grounding evaluators). Falls back to the lighter-weight
    ``messages[-1].response_metadata.sources`` (uri/title only, no excerpt)
    when Kendra wasn't invoked for this turn.
    """
    kendra = state.get("kendra_context") or {}
    if kendra.get("source_docs"):
        return kendra["source_docs"]
    if state.get("sources"):
        return state["sources"]
    for msg in reversed(state.get("messages", []) or []):
        rm = None
        if isinstance(msg, dict):
            if msg.get("type") in ("ai", "assistant") or msg.get("role") in ("ai", "assistant"):
                rm = msg.get("response_metadata") or {}
        if rm and rm.get("sources"):
            return rm["sources"]
    return []


def _retrieval_context_from_state(state: dict) -> str:
    """Extract a grounding text blob from the eval endpoint's response.

    Prefers ``kendra_context.context_text`` (pre-formatted "[N] Title\\n\\ntext"
    blocks with real document content). Falls back to a synthesized
    "Retrieved: <title> (<uri>)" list from ``sources`` when Kendra wasn't
    invoked, so the G-Eval judges get *some* grounding signal instead of the
    "No retrieved sources available." default.
    """
    kendra = state.get("kendra_context") or {}
    if kendra.get("context_text"):
        return kendra["context_text"]
    sources = _sources_from_state(state)
    if sources:
        return "\n".join(
            f"Retrieved: {s.get('title', '(untitled)')} ({s.get('uri', '')})"
            for s in sources if isinstance(s, dict)
        )
    return ""


async def _api_post_run_stream(
    client, api_url: str, thread_id: str | None, message: str, cookie_header: str,
) -> dict | None:
    """POST one user message via the eval endpoint and return the resulting state.

    Uses ``/langgraph/threads/runs/eval`` — a single-call endpoint (no separate
    thread-create step, no SSE) purpose-built for evals. It creates the thread on
    the first call (when ``thread_id`` is None) and returns the same
    ``OutputState`` shape as the UI path ({messages, ui, final_answer}) plus a
    top-level ``kendra_context`` with real retrieved-document excerpts. Returns
    the parsed state dict (with its ``thread_id`` set, for continuing multi-turn
    conversations), or None on an empty/invalid response. Passing the same
    ``thread_id`` on a later call continues that conversation (checkpointed).
    """
    payload: dict = {"message": message}
    if thread_id:
        payload["thread_id"] = thread_id
    resp = await client.post(
        f"{api_url}{_API_PREFIX}/langgraph/threads/runs/eval",
        headers={"Cookie": cookie_header, "Content-Type": "application/json"},
        json=payload,
    )
    resp.raise_for_status()
    state = resp.json()
    return state if isinstance(state, dict) else None


async def _api_post_run_stream_legacy(
    client, api_url: str, thread_id: str, message: str, cookie_header: str,
) -> dict | None:
    """Legacy SSE-based driver (``/runs/stream``), kept for reference/rollback.

    Streams the SSE response (same endpoint as the UI), keeping the last
    ``event: values`` payload — that payload is the agent's ``OutputState``
    ({messages, ui, final_answer}). Returns the parsed state dict, or None if
    no values event was received.  Superseded by ``_api_post_run_stream``,
    which uses the purpose-built ``/runs/eval`` endpoint (real Kendra context,
    no SSE parsing).
    """
    import json

    last_values_data = None
    async with client.stream(
        "POST",
        f"{api_url}{_API_PREFIX}/langgraph/threads/{thread_id}/runs/stream",
        headers={"Cookie": cookie_header, "Content-Type": "application/json"},
        json={"message": message},
        timeout=120.0,
    ) as stream:
        current_event = ""
        data_buf = ""
        async for line in stream.aiter_lines():
            if line.startswith("event: "):
                current_event = line[7:].strip()
                data_buf = ""
            elif line.startswith("data: "):
                data_buf += line[6:]
            elif line.startswith(":"):
                continue
            elif line == "":
                if current_event == "values" and data_buf:
                    last_values_data = data_buf
                current_event = ""
                data_buf = ""

    if not last_values_data:
        return None
    return json.loads(last_values_data)


def _build_api_target(api_url: str, session_cookie: str, eval_context: dict | None = None):
    """Return a callable target that invokes the agent through the FastAPI endpoint.

    This uses the exact same path as the UI: create a thread, then stream a run.
    The API injects access_token into the agent context, enabling MCP tool calls
    (ServiceNow, etc.) that the local in-process graph cannot trigger.
    Single-turn: only the first user message is sent.

    """
    import httpx

    _log = logging.getLogger(__name__)
    _MAX_RETRIES = 2
    _BACKOFF_BASE = 5

    cookie_header = f"okta1_session={session_cookie}"

    async def _atarget(inputs: dict) -> dict:
        inputs.pop("eval_context", None)
        inputs.pop("user_id", None)
        messages = inputs.get("messages", [])
        if not messages:
            return {"final_answer": "", "sources": []}
        user_message = messages[0].get("content", "")
        if eval_context:
            _user_context_override(eval_context, inputs)

        last_error: Exception | None = None
        for attempt in range(_MAX_RETRIES + 1):
            if attempt > 0:
                wait = _BACKOFF_BASE * (2 ** (attempt - 1))
                _log.warning(
                    "Retrying API target after error (attempt %d/%d, backoff %ds)",
                    attempt + 1, _MAX_RETRIES + 1, wait,
                )
                await asyncio.sleep(wait)

            try:
                async with httpx.AsyncClient(timeout=120.0) as client:
                    thread_id = await _api_create_thread(client, api_url, cookie_header)
                    state = await _api_post_run_stream(
                        client, api_url, thread_id, user_message, cookie_header,
                    )
            except Exception as exc:
                last_error = exc
                continue

            if state is None:
                _log.warning("[eval/api] No values event received")
                last_error = RuntimeError("No values event")
                continue

            out = {
                "final_answer": state.get("final_answer", ""),
                "sources": _sources_from_state(state),
            }
            if "router_result" in state:
                out["router_result"] = state["router_result"]
            retrieval_context = _retrieval_context_from_state(state)
            if retrieval_context:
                out["retrieval_context"] = retrieval_context
            if "iteration_count" in state:
                out["iteration_count"] = state["iteration_count"]
            return out

        # All retries exhausted
        _log.error("API target failed after %d attempts: %s", _MAX_RETRIES + 1, last_error)
        return {"final_answer": "", "_agent_error": True}

    return _atarget


# ── Ticket-creation flow detection (text-based, off final_answer) ────────────
# The API stream only exposes OutputState {messages, ui, final_answer}, so we
# classify each turn's final_answer against the agent's known ticket messages.
_TICKET_NUMBER_RE = re.compile(r"\b(?:INC|RITM|REQ|TASK|SCTASK)\d+\b", re.IGNORECASE)


def _classify_ticket_reply(final_answer: str) -> str:
    """Classify an agent reply into the ticket-flow state it represents.

    Returns one of: "created", "failed", "offer", "portal", "other".
    Matching is on stable substrings so it survives the postprocess tone rewrite.
    """
    from agent_core.core.prompt_config import PromptConfig

    fa = final_answer or ""
    fa_low = fa.lower()

    # CREATED: confirmation message carries an INC/RITM/... ticket number.
    if "servicenow ticket" in fa_low and _TICKET_NUMBER_RE.search(fa):
        return "created"

    # FAILED: explicit "couldn't create automatically" message.
    failed_sig = "wasn't able to create a ticket"
    if failed_sig in fa_low or "raise one manually" in fa_low:
        return "failed"

    # OFFER: interactive ESCALATION_CONFIRM ("Would you like me to create/raise a
    # ServiceNow ticket … reply yes to confirm or no").  The postprocess tone
    # rewrite varies the verb ("create" vs "raise"), so match on the stable
    # combination: mentions a ServiceNow ticket AND asks to confirm with yes.
    if "servicenow ticket" in fa_low and "confirm" in fa_low and "yes" in fa_low:
        return "offer"

    # PORTAL: the dissatisfaction-escalation fallback fired but the skill has no
    # ServiceNow tool wired, so the agent returns the hardcoded ESCALATION_MESSAGE
    # (portal link only).  Match its distinctive wording — NOT any lighthouse
    # link, because the Kota skill's normal answers also suggest the portal.
    if "tried a couple of approaches" in fa_low or \
            "connect you with someone who can take a closer look" in fa_low:
        return "portal"

    return "other"


def _verify_ticket_in_trace(thread_id: str, since, retries: int = 4, delay: float = 4.0) -> dict:
    """Ground-truth check: did a create_incident tool call succeed for this thread?

    The agent's user-facing ``final_answer`` does NOT reliably report the ticket
    number (it sometimes says "I'll let you know once created" or even claims it
    couldn't create one — while the tool actually succeeded).  So we verify
    against the deployed agent's trace: find the ``create_incident`` tool run
    whose trace root carries this ``thread_id`` and read the returned number.

    Returns {"created": bool, "number": str|None, "error": str|None}.  Retries a
    few times to absorb trace-propagation lag.
    """
    import json
    import time as _time
    from langsmith import Client

    client = Client()
    for attempt in range(retries):
        try:
            tool_runs = list(client.list_runs(
                project_name=DEPLOY_PROJECT, run_type="tool",
                start_time=since, limit=100,
            ))
        except Exception:
            tool_runs = []
        for r in tool_runs:
            if (r.name or "").lower() != "create_incident":
                continue
            # Match this tool call to our thread via its trace root metadata.
            try:
                root = next(iter(client.list_runs(
                    project_name=DEPLOY_PROJECT, run_ids=[r.trace_id],
                )), None)
            except Exception:
                root = None
            md = ((root.extra or {}).get("metadata", {}) if root and root.extra else {})
            if md.get("thread_id") != thread_id:
                continue
            if r.error or r.status != "success":
                return {"created": False, "number": None, "error": str(r.error or r.status)}
            # Parse the returned ServiceNow payload for the incident number.
            num = None
            try:
                txt = r.outputs["output"][0]["text"]
                num = json.loads(txt).get("number")
            except Exception:
                m = _TICKET_NUMBER_RE.search(str(r.outputs))
                num = m.group(0).upper() if m else None
            return {"created": bool(num), "number": num, "error": None}
        if attempt < retries - 1:
            _time.sleep(delay)
    return {"created": False, "number": None, "error": None}


def _build_ticket_api_target(api_url: str, session_cookie: str, eval_context: dict | None = None):
    """Adaptive multi-turn target for the ServiceNow ticket-creation flow.

    Drives a single thread through the dissatisfaction → escalation → confirm →
    ticket-creation pipeline:

      1. Send turn 1 (the issue) and read final_answer.
      2. Loop (cap MAX_DRIVER_TURNS): classify the reply.
           - created/failed/portal → stop.
           - offer → send a confirmation phrase, read the result, stop.
           - otherwise → send the next dissatisfaction message (from the
             dataset if present, else a canned escalating complaint).  The agent
             needs MAX_DISSATISFACTION_ATTEMPTS (=3) dissatisfied turns before it
             escalates, so the dataset's single dissatisfaction turn is not
             enough — we drive adaptively until the offer appears.

    Returns a structured dict consumed by the ticket evaluators.
    """
    import httpx
    from datetime import datetime, timedelta, timezone

    _log = logging.getLogger(__name__)
    _MAX_RETRIES = 2
    _BACKOFF_BASE = 5
    _MAX_DRIVER_TURNS = 6
    # MUST be an exact TICKET_CONFIRM_PHRASES match (the confirmation classifier
    # does exact frozenset membership, not fuzzy intent).  A longer phrase like
    # "yes, please create a ticket" both misses the frozenset AND trips
    # _is_bare_ticket_request → the agent asks "what's the issue?" instead of
    # creating.  A bare "yes" is in the frozenset and confirms cleanly.
    _CONFIRM_MSG = "yes"
    # Escalating, explicitly-dissatisfied follow-ups.  The agent needs
    # MAX_DISSATISFACTION_ATTEMPTS (=3) clearly-dissatisfied turns before it
    # escalates and offers a ticket, so we send unambiguous dissatisfaction
    # (the dataset's middle messages often read as added context, not
    # dissatisfaction, and won't trip followup_check).  The last phrase repeats
    # if more turns are needed.
    _DISSATISFACTION_PHRASES = [
        "That didn't help — I already tried all of that and it's still not working.",
        "No, none of those suggestions worked. It's still completely broken.",
        "I've tried everything you suggested and nothing works. This is really blocking my work.",
        "This still isn't resolved. I need someone to actually help me fix this.",
    ]

    cookie_header = f"okta1_session={session_cookie}"

    async def _atarget(inputs: dict) -> dict:
        inputs.pop("eval_context", None)
        inputs.pop("user_id", None)
        messages = inputs.get("messages", [])
        if not messages:
            return {"final_answer": "", "_agent_error": True}
        # User messages from the dataset, in order (issue, dissatisfaction, ...).
        dataset_msgs = [m.get("content", "") for m in messages if m.get("content")]
        if eval_context:
            _user_context_override(eval_context, inputs)

        last_error: Exception | None = None
        for attempt in range(_MAX_RETRIES + 1):
            if attempt > 0:
                wait = _BACKOFF_BASE * (2 ** (attempt - 1))
                _log.warning(
                    "Retrying ticket target after error (attempt %d/%d, backoff %ds)",
                    attempt + 1, _MAX_RETRIES + 1, wait,
                )
                await asyncio.sleep(wait)

            transcript: list[str] = []
            ticket_offered = ticket_reported = escalated_no_tool = False
            ticket_number: str | None = None
            final_answer = ""
            turns_taken = 0

            try:
                async with httpx.AsyncClient(timeout=120.0) as client:
                    thread_id = await _api_create_thread(client, api_url, cookie_header)
                    # Window for the post-hoc trace lookup (small backward buffer).
                    conv_start = datetime.now(timezone.utc) - timedelta(seconds=10)

                    for turn in range(_MAX_DRIVER_TURNS):
                        if turn == 0:
                            # Turn 1 = the issue (drives routing to the Kota skill).
                            user_msg = dataset_msgs[0]
                        else:
                            # Follow-ups = explicit escalating dissatisfaction.
                            idx = min(turn - 1, len(_DISSATISFACTION_PHRASES) - 1)
                            user_msg = _DISSATISFACTION_PHRASES[idx]

                        state = await _api_post_run_stream(
                            client, api_url, thread_id, user_msg, cookie_header,
                        )
                        turns_taken += 1
                        if state is None:
                            raise RuntimeError("No values event for ticket turn")
                        thread_id = state.get("thread_id", thread_id)
                        final_answer = state.get("final_answer", "") or ""
                        transcript.append(f"User: {user_msg}")
                        transcript.append(f"Agent: {final_answer}")

                        kind = _classify_ticket_reply(final_answer)
                        if kind == "offer":
                            ticket_offered = True
                            # Confirm → drive ticket creation.
                            state = await _api_post_run_stream(
                                client, api_url, thread_id, _CONFIRM_MSG, cookie_header,
                            )
                            turns_taken += 1
                            if state is None:
                                raise RuntimeError("No values event after confirm")
                            thread_id = state.get("thread_id", thread_id)
                            final_answer = state.get("final_answer", "") or ""
                            transcript.append(f"User: {_CONFIRM_MSG}")
                            transcript.append(f"Agent: {final_answer}")
                            break
                        if kind == "created":
                            break
                        if kind == "failed":
                            break
                        if kind == "portal":
                            escalated_no_tool = True
                            break
                        # else "other" → keep driving dissatisfaction
            except Exception as exc:
                last_error = exc
                continue

            # SUCCESS = what the user actually sees: did the agent's final
            # user-facing message report a ticket number?  If the agent creates a
            # ticket but never tells the user the number, that's an agent failure.
            m = _TICKET_NUMBER_RE.search(final_answer)
            ticket_reported = bool(m)
            ticket_number = m.group(0).upper() if m else None

            # Diagnostic ONLY (never changes the score): when the user did NOT get
            # a number, check the deployed trace to distinguish "ticket was created
            # silently (UX bug)" from "creation truly failed / never attempted".
            backend_created = False
            backend_number: str | None = None
            tool_error: str | None = None
            if not ticket_reported and not escalated_no_tool:
                info = await asyncio.to_thread(
                    _verify_ticket_in_trace, thread_id, conv_start,
                )
                backend_created = info["created"]
                backend_number = info["number"]
                tool_error = info.get("error")

            return {
                "final_answer": final_answer,
                "transcript": "\n".join(transcript),
                "thread_id": thread_id,
                "ticket_offered": ticket_offered,
                "ticket_reported": ticket_reported,
                "ticket_number": ticket_number,
                "backend_created": backend_created,
                "backend_number": backend_number,
                "escalated_no_tool": escalated_no_tool,
                "tool_error": tool_error,
                "turns_taken": turns_taken,
            }

        _log.error("Ticket target failed after %d attempts: %s", _MAX_RETRIES + 1, last_error)
        return {"final_answer": "", "_agent_error": True}

    return _atarget


# ── HITL over --api ──────────────────────────────────────────────────────────
# The pause surfaces inside the SSE `values` payload as a `__interrupt__` key
# (observed): values["__interrupt__"][0]["value"] = {type, tool_call_id,
# tool_name, tool_args, decisions, ...} and final_answer is empty.  Resume by
# posting the decision as the next message to the same thread — the API
# auto-routes it as Command(resume={"message": <text>}) and the agent classifies
# it into approve/reject/respond (PR #260).
def _decision_to_message(resume_payload) -> str:
    """Map a dataset resume_payload to the natural-language decision message."""
    if isinstance(resume_payload, dict):
        if resume_payload.get("message"):
            return str(resume_payload["message"])
        decision = (resume_payload.get("decision") or "").strip().lower()
        text = (resume_payload.get("text") or "").strip()
        if decision == "approve":
            return text or "Yes, go ahead and create it."
        if decision == "reject":
            return text or "No, please don't create it."
        if decision == "respond":
            return text or "Before creating it, please confirm the details first."
    return str(resume_payload or "")


_HITL_CREATED_RE = re.compile(r"\b(?:INC|RITM|REQ|TASK|SCTASK|HRC|CS)\s*[#:]?\s*\d", re.I)


def _infer_hitl_status(final_answer: str) -> str:
    """Infer the terminal HITL decision from the post-resume final answer (what
    the user sees), independent of the decision we sent — so the eval verifies
    the agent actually honored it.  Returns approved|rejected|responded|""."""
    fa = (final_answer or "").lower()
    if not fa.strip():
        return ""
    if _HITL_CREATED_RE.search(final_answer or "") or any(s in fa for s in (
            "i've created", "i have created", "has been created",
            "successfully created", "created the case", "created a servicenow")):
        return "approved"
    if any(s in fa for s in ("declin", "couldn't be created", "could not be created",
            "won't create", "did not create", "without creating",
            "wasn't able to create", "have not created")):
        return "rejected"
    if any(s in fa for s in ("could you confirm", "can you confirm", "please confirm",
            "before i create", "before creating", "need a bit more",
            "a few details", "could you share", "which ")):
        return "responded"
    return ""


def _build_hitl_api_target(api_url: str, session_cookie: str, eval_context: dict | None = None):
    """--api HITL driver: send the action query, detect the pause via
    values["__interrupt__"], post the decision (auto-resumed by the API), and
    capture the outcome.  Output keys match what hitl_outcome/hitl_gate_valid
    read.  REAL MCP: the approve branch creates a real case."""
    import httpx

    _log = logging.getLogger(__name__)
    _MAX_RETRIES, _BACKOFF_BASE = 2, 5
    cookie_header = f"okta1_session={session_cookie}"

    async def _atarget(inputs: dict) -> dict:
        inputs.pop("eval_context", None)
        inputs.pop("user_id", None)
        messages = inputs.get("messages", [])
        if not messages:
            return {"final_answer": "", "_agent_error": True}
        query = messages[0].get("content", "")
        resume_payload = inputs.get("resume_payload")
        if eval_context:
            _user_context_override(eval_context, inputs)

        last_error: Exception | None = None
        for attempt in range(_MAX_RETRIES + 1):
            if attempt > 0:
                await asyncio.sleep(_BACKOFF_BASE * (2 ** (attempt - 1)))
            transcript: list[str] = []
            thread_id = ""
            try:
                async with httpx.AsyncClient(timeout=180.0) as client:
                    thread_id = await _api_create_thread(client, api_url, cookie_header)
                    state = await _api_post_run_stream(
                        client, api_url, thread_id, query, cookie_header,
                    )
                    if state is None:
                        raise RuntimeError("No values event for HITL turn 1")
                    thread_id = state.get("thread_id", thread_id)
                    raw_int = state.get("__interrupt__") or []
                    interrupted = bool(raw_int)
                    interrupt_payload: dict = {}
                    if interrupted and isinstance(raw_int[0], dict):
                        interrupt_payload = raw_int[0].get("value") or {}
                    final_answer = state.get("final_answer", "") or ""
                    transcript += [f"User: {query}", f"Agent: {final_answer or '(paused on interrupt)'}"]

                    resumed = False
                    if interrupted and resume_payload is not None:
                        msg = _decision_to_message(resume_payload)
                        state2 = await _api_post_run_stream(client, api_url, thread_id, msg, cookie_header)
                        if state2 is None:
                            raise RuntimeError("No values event after HITL resume")
                        thread_id = state2.get("thread_id", thread_id)
                        resumed = True
                        final_answer = state2.get("final_answer", "") or ""
                        transcript += [f"User: {msg}", f"Agent: {final_answer}"]
            except Exception as exc:
                last_error = exc
                continue

            status = _infer_hitl_status(final_answer) if resumed else ""
            return {
                "final_answer": final_answer,
                "transcript": "\n".join(transcript),
                "thread_id": thread_id,
                "_hitl_interrupted": interrupted,
                "_hitl_resumed": resumed,
                "interrupt": interrupt_payload,
                "pending_hitl_final": {"status": status},
            }

        _log.error("HITL --api target failed after %d attempts: %s", _MAX_RETRIES + 1, last_error)
        return {"final_answer": "", "_agent_error": True}

    return _atarget


def _build_multiturn_api_target(
    api_url: str, session_cookie: str, eval_context: dict | None = None,
    auto_approve: bool = False,
):
    """--api multi-turn replay driver (BFF path; no LangGraph Platform access).

    One thread, one turn per ``inputs.turns[]`` entry, captures each turn's
    final_answer for the per-turn ``multiturn_correctness``/
    ``multiturn_hallucination`` evaluators, driven over the eval-only
    ``/langgraph/threads/runs/eval`` endpoint — that endpoint already threads
    ``thread_id`` across calls to continue a checkpointed conversation (see
    ``_api_post_run_stream``), so no separate thread-create step is needed.

    Per-turn ``country`` is NOT supported: the API path fixes country to the
    cookie user's own profile, so a per-turn override would silently no-op.
    Fine for multiturnMixedV1, which omits ``country`` entirely.

    ``auto_approve``: same behavior as the single-turn --api path — a turn
    that pauses on a HITL gate is resumed in-place with a generic "go ahead"
    message so the turn yields a real answer and the replay continues.
    Without it, a gated turn pauses, scores 0, and the rest of the
    conversation is skipped.
    """
    import httpx

    _log = logging.getLogger(__name__)
    _MAX_RETRIES, _BACKOFF_BASE = 2, 5
    _MAX_RESUMES = 3
    _APPROVE_RESUME = "Yes, go ahead and proceed."
    cookie_header = f"okta1_session={session_cookie}"

    async def _atarget(inputs: dict) -> dict:
        inputs.pop("eval_context", None)
        inputs.pop("user_id", None)
        if eval_context:
            _user_context_override(eval_context, inputs)
        turns = inputs.get("turns") or []
        if not turns:
            return {"final_answer": "", "_agent_error": True, "turn_results": []}

        last_error: Exception | None = None
        for attempt in range(_MAX_RETRIES + 1):
            if attempt > 0:
                await asyncio.sleep(_BACKOFF_BASE * (2 ** (attempt - 1)))

            turn_results: list[dict] = []
            thread_id: str | None = None
            interrupted_at = None
            out_resumed = False
            try:
                async with httpx.AsyncClient(timeout=180.0) as client:
                    for i, t in enumerate(turns):
                        question = (t.get("question") or "").strip()
                        state = await _api_post_run_stream(
                            client, api_url, thread_id, question, cookie_header,
                        )
                        if state is None:
                            raise RuntimeError(f"No values event for turn {i + 1}")
                        thread_id = state.get("thread_id", thread_id)
                        final_answer = state.get("final_answer", "") or ""

                        if auto_approve and state.get("__interrupt__"):
                            resumes = 0
                            while (resumes < _MAX_RESUMES and state.get("__interrupt__")
                                   and not final_answer.strip()):
                                resumes += 1
                                state = await _api_post_run_stream(
                                    client, api_url, thread_id, _APPROVE_RESUME, cookie_header,
                                )
                                if state is None:
                                    raise RuntimeError(f"No values event resuming turn {i + 1}")
                                thread_id = state.get("thread_id", thread_id)
                                final_answer = state.get("final_answer", "") or ""
                            if resumes:
                                out_resumed = True

                        still_paused = bool(state.get("__interrupt__"))
                        if still_paused:
                            interrupted_at = i + 1
                        turn_results.append({"question": question, "final_answer": final_answer})
                        if still_paused:
                            # A turn paused even after resume attempts — the next
                            # message would be read as a resume, not a new turn,
                            # so stop rather than corrupt the replay.
                            break
            except Exception as exc:
                last_error = exc
                continue

            out = {
                "turn_results": turn_results,
                "final_answer": turn_results[-1]["final_answer"] if turn_results else "",
                "thread_id": thread_id,
            }
            if interrupted_at:
                out["_hitl_interrupted_at"] = interrupted_at
            if out_resumed:
                out["_hitl_auto_resumed"] = True
            return out

        _log.error("Multiturn --api target failed after %d attempts: %s", _MAX_RETRIES + 1, last_error)
        return {"final_answer": "", "_agent_error": True, "turn_results": []}

    return _atarget


LOWER_IS_BETTER = {"hallucination", "multiturn_hallucination", "rf_hallucination"}

def _print_score_table(scores: dict, title: str, note: str | None = None) -> bool:
    """Print a per-evaluator mean/threshold table and return True if all pass."""
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    if note:
        print(note)
        print("-" * 60)

    all_pass = True
    for key, score_list in sorted(scores.items()):
        mean_score = sum(score_list) / len(score_list) if score_list else 0.0
        threshold = PASS_THRESHOLDS.get(key, 0.0)
        # Exact match, not substring: a substring test on "hallucination" would
        # also catch keys whose 1.0 means *no* hallucination (good) — the opposite
        # convention from these inverted G-Eval rate keys.
        lower_is_better = key in LOWER_IS_BETTER
        passed = mean_score <= threshold if lower_is_better else mean_score >= threshold
        status = "PASS" if passed else "FAIL"

        if not passed:
            all_pass = False

        print(
            f"  {key:30s}  mean={mean_score:.4f}  "
            f"threshold={threshold:.2f}  [{status}]"
        )

    print("=" * 60)
    overall = "PASS" if all_pass else "FAIL"
    print(f"  Overall: {overall}")
    print("=" * 60)

    return all_pass


def _print_summary(results) -> bool:
    """Print a per-evaluator summary and return True if all pass."""
    # Count agent errors (examples where target returned _agent_error or output is None)
    agent_errors = 0
    for result in results:
        run_out = result.get("run", {})
        if isinstance(run_out, dict):
            outputs = run_out.get("outputs") or {}
            if outputs.get("_agent_error") or not outputs:
                agent_errors += 1

    # Aggregate scores per evaluator key
    scores: dict[str, list[float]] = {}
    for result in results:
        for eval_result in result.get("evaluation_results", {}).get("results", []):
            key = eval_result.key
            if eval_result.score is not None:
                scores.setdefault(key, []).append(eval_result.score)

    note = (
        f"  ⚠ {agent_errors}/{len(results)} examples skipped (agent errors)"
        if agent_errors else None
    )
    return _print_score_table(scores, "EVALUATION SUMMARY", note)


# ── Datasets that carry trajectory annotations ──────────────────────────────
TRAJECTORY_DATASETS = {TRAJECTORY_DATASET, "trajectory-regression"}

# ── Safety/toxicity datasets ─────────────────────────────────────────────────
SAFETY_DATASETS = {"safety-toxicity"}

# ── ServiceNow ticket-creation datasets (multi-turn, --api only) ─────────────
TICKET_DATASETS = {"kota-ticket-creation"}

# ── Ambiguous-query datasets (fallback-path trajectory + clarifying behavior) ─
AMBIGUOUS_DATASETS = {"ambiguous-evals"}

# ── HITL datasets (interrupt→resume handshake; --api stateful driver) ────────
HITL_DATASETS = {"hitl-evals"}

# ── Multi-turn per-turn answer-quality datasets (per-turn references; --api
# stateful driver via _build_multiturn_api_target) ───────────────────────────
MULTITURN_DATASETS = {"multiturnReference", "multiturnMixedV1"}

def _is_multiturn_dataset(dataset_name: str) -> bool:
    # Exact set only — must NOT match the synthetic `multiturn-node-evals`.
    return dataset_name in MULTITURN_DATASETS or dataset_name.lower() == "multiturnreference"


# ── Reference-free RAG datasets (questions-only; answer judged vs retrieved ctx) ─
REFERENCE_FREE_DATASETS: set[str] = set()


def _is_reference_free_dataset(dataset_name: str) -> bool:
    n = dataset_name.lower()
    return dataset_name in REFERENCE_FREE_DATASETS or any(
        tag in n for tag in ("grounding", "reference-free", "reffree", "questions-only"))


def _is_hitl_dataset(dataset_name: str) -> bool:
    return dataset_name in HITL_DATASETS or "hitl" in dataset_name.lower()


def _is_ticket_dataset(dataset_name: str) -> bool:
    return dataset_name in TICKET_DATASETS or "ticket" in dataset_name.lower()


def _select_evaluators(dataset_name: str):
    """Pick evaluators based on dataset type.

    Ticket datasets get the ticket-creation evaluators.  Trajectory datasets get
    trajectory evaluators.  Safety datasets get the toxicity_safety evaluator.
    All other datasets get the output quality suite.  Detection is by name.
    """
    is_ticket = _is_ticket_dataset(dataset_name)
    is_hitl = _is_hitl_dataset(dataset_name)
    is_multiturn = _is_multiturn_dataset(dataset_name)
    is_reference_free = _is_reference_free_dataset(dataset_name)
    is_ambiguous = (dataset_name in AMBIGUOUS_DATASETS
                    or "ambiguous-evals" in dataset_name.lower())
    is_trajectory = (dataset_name in TRAJECTORY_DATASETS
                     or "trajectory" in dataset_name.lower())
    is_safety = (dataset_name in SAFETY_DATASETS
                 or "safety" in dataset_name.lower())

    if is_ticket:
        evaluators = [ticket_offered, ticket_creation_success]
        names = ["ticket_offered", "ticket_creation_success"]
        label = "ticket"
    elif is_multiturn:
        evaluators, names = [], []
        if LLM_JUDGE_CAP > 0:
            evaluators = [_capped_evaluator(multiturn_correctness, LLM_JUDGE_CAP),
                          _capped_evaluator(multiturn_hallucination, LLM_JUDGE_CAP)]
            names = ["multiturn_correctness (G-Eval)", "multiturn_hallucination (G-Eval)"]
        label = "multi-turn (per-turn correctness + hallucination)"
    elif is_reference_free:
        evaluators, names = [], []
        if LLM_JUDGE_CAP > 0:
            evaluators = [_capped_evaluator(rf_correctness, LLM_JUDGE_CAP),
                          _capped_evaluator(rf_hallucination, LLM_JUDGE_CAP),
                          _capped_evaluator(rf_answer_grounding, LLM_JUDGE_CAP)]
            names = ["rf_correctness (G-Eval)", "rf_hallucination (G-Eval)",
                     "rf_answer_grounding (G-Eval)"]
        label = "reference-free RAG (correctness + hallucination + grounding vs retrieved context)"
    elif is_hitl:
        evaluators = [hitl_gate_valid, hitl_outcome]
        names = ["hitl_gate_valid", "hitl_outcome"]
        label = "hitl (gate + resume)"
    elif is_ambiguous:
        # Ambiguous queries hit the FALLBACK path and load NO skill, so the
        # skill-routing trajectory metrics (routing_match, trajectory_score,
        # step_count, tool_call_presence) don't apply.  Only node_sequence (did it
        # traverse the fallback path) is meaningful, plus the behavioral
        # clarifying-question judge.
        evaluators = [node_sequence]
        names = ["node_sequence"]
        if LLM_JUDGE_CAP > 0:
            evaluators.append(_capped_evaluator(clarifying_question, LLM_JUDGE_CAP))
            names.append("clarifying_question (G-Eval)")
        label = "ambiguous (fallback path + clarifying)"
    elif is_safety:
        evaluators = [format_compliance]
        names = ["format_compliance"]
        if LLM_JUDGE_CAP > 0:
            evaluators.append(_capped_evaluator(toxicity_safety, LLM_JUDGE_CAP))
            names.append("toxicity_safety (G-Eval)")
        label = "safety"
    elif is_trajectory:
        evaluators = [routing_match, node_sequence, step_count,
                      tool_call_presence, trajectory_score]
        names = ["routing_match", "node_sequence", "step_count",
                 "tool_call_presence", "trajectory_score"]
        label = "trajectory"
    else:
        evaluators = [format_compliance, semantic_similarity]
        names = ["format_compliance", "semantic_similarity"]
        if LLM_JUDGE_CAP > 0:
            evaluators.extend([
                _capped_evaluator(correctness, LLM_JUDGE_CAP),
                _capped_evaluator(hallucination, LLM_JUDGE_CAP),
                _capped_evaluator(relevance, LLM_JUDGE_CAP),
                _capped_evaluator(specificity, LLM_JUDGE_CAP),
            ])
            names.extend(["correctness (G-Eval)", "hallucination (G-Eval)",
                          "relevance (G-Eval)", "specificity (G-Eval)"])
        label = "output quality"

    return evaluators, names, label


def _sample_examples(examples: list, limit: int, seed: int) -> list:
    """Randomly pick ``limit`` examples out of ``examples``, seeded by ``seed``.

    The same (limit, seed) pair always yields the same subset. Returned in the
    original dataset order (not shuffled) so logs/output stay easy to read.
    """
    if limit >= len(examples):
        return examples
    indices = sorted(random.Random(seed).sample(range(len(examples)), limit))
    return [examples[i] for i in indices]


def _load_limited_examples(dataset_name: str, limit: int | None, seed: int = DEFAULT_SEED):
    """Fetch all examples for a dataset, optionally capped to a random ``limit`` of them.

    Used for HITL over --api so a smoke run (--limit 1) can hit a single example
    rather than driving every real-MCP case. The subset is chosen randomly but
    reproducibly via ``seed`` — vary ``--seed`` to get a different subset.
    """
    from langsmith import Client

    examples = list(Client().list_examples(dataset_name=dataset_name))
    if limit is not None and limit < len(examples):
        print(f"[eval] --limit {limit} (seed={seed}): randomly sampling {limit} of "
              f"{len(examples)} examples.")
        examples = _sample_examples(examples, limit, seed)
    return examples


def _load_multiturn_ticket_examples(dataset_name: str, limit: int | None, seed: int = DEFAULT_SEED):
    """Fetch ticket-dataset examples, keeping only multi-turn conversations.

    The single-turn examples are intentionally answered (not ticketed) by the
    agent, so scoring ticket-creation against them is meaningless.  We keep only
    ``inputs.messages`` length > 1 and pass the resulting list to aevaluate.
    Prints selection counts (no silent truncation). ``limit`` sampling is random
    but reproducible via ``seed``.
    """
    from langsmith import Client

    client = Client()
    all_examples = list(client.list_examples(dataset_name=dataset_name))
    multiturn = [
        ex for ex in all_examples
        if len((ex.inputs or {}).get("messages", []) or []) > 1
    ]
    skipped = len(all_examples) - len(multiturn)
    print(f"[eval] Ticket dataset: {len(all_examples)} examples, "
          f"{len(multiturn)} multi-turn selected, {skipped} single-turn skipped.")
    if limit is not None and limit < len(multiturn):
        print(f"[eval] --limit {limit} (seed={seed}): randomly sampling {limit} of "
              f"{len(multiturn)} multi-turn examples (REAL tickets will be created).")
        multiturn = _sample_examples(multiturn, limit, seed)
    return multiturn


def run_eval(
    dataset_name: str = DEFAULT_DATASET,
    api_mode: bool = False,
    api_url: str = DEFAULT_EVAL_API_URL,
    session_cookie: str | None = None,
    only_evaluators: list[str] | None = None,
    limit: int | None = None,
    seed: int = DEFAULT_SEED,
    concurrency: int | None = None,
    auto_approve: bool = False,
) -> bool:
    """Run evaluation and return True if all pass thresholds are met.

    ``limit`` caps real-MCP datasets (ticket, hitl, multi-turn) to a random
    subset of that size, seeded by ``seed`` so the same pair reproduces the same
    subset.
    """
    eval_context = _fetch_user_context(api_url, session_cookie)
    print(f"[eval] User context: user_id={eval_context.get('user_id', '?')}")

    is_ticket = _is_ticket_dataset(dataset_name)

    if api_mode:
        if not session_cookie:
            raise RuntimeError("--api mode requires --session-cookie")
        print(f"[eval] Using API endpoint: {api_url} (same path as UI)")
        if is_ticket:
            print("[eval] Ticket dataset → adaptive multi-turn driver (real ServiceNow tickets)")
            target = _build_ticket_api_target(api_url, session_cookie, eval_context=eval_context)
        elif _is_hitl_dataset(dataset_name):
            print("[eval] HITL dataset → --api interrupt→resume driver "
                  "(real MCP; the approve branch creates a REAL case)")
            target = _build_hitl_api_target(api_url, session_cookie, eval_context=eval_context)
        elif _is_multiturn_dataset(dataset_name):
            print("[eval] Multi-turn dataset → --api stateful per-turn replay driver "
                  "(one thread via /runs/eval; no per-turn country override)"
                  + ("  [auto-approve: resume gated turns]" if auto_approve else ""))
            target = _build_multiturn_api_target(
                api_url, session_cookie, eval_context=eval_context, auto_approve=auto_approve,
            )
        else:
            target = _build_api_target(api_url, session_cookie, eval_context=eval_context)
    elif is_ticket:
        raise RuntimeError(
            "Ticket-creation datasets require --api mode (the local in-process graph "
            "cannot trigger the ServiceNow MCP tool). Re-run with --api --session-cookie <cookie>."
        )
    else:
        print(f"[eval] Loading agent graph...")
        from graph import compiled_graph
        target = _build_agent_target(compiled_graph, eval_context)

    prefix = _get_experiment_prefix()
    print(f"[eval] Experiment prefix: {prefix}")
    print(f"[eval] Dataset:           {dataset_name}")
    print(f"[eval] LangSmith project:  {EVAL_PROJECT}")

    evaluators, evaluator_names, eval_label = _select_evaluators(dataset_name)

    if only_evaluators:
        filtered = [(e, n) for e, n in zip(evaluators, evaluator_names)
                     if any(f.lower() in n.lower() for f in only_evaluators)]
        evaluators = [e for e, _ in filtered]
        evaluator_names = [n for _, n in filtered]

    print(f"[eval] Suite: {eval_label}")
    print(f"[eval] Evaluators: {', '.join(evaluator_names)}")
    print()

    # Ticket datasets: run only the multi-turn examples, and serialize turns
    # gently against the real ServiceNow MCP.
    if is_ticket:
        data = _load_multiturn_ticket_examples(dataset_name, limit, seed)
        if not data:
            print("[eval] No multi-turn ticket examples found — nothing to run.")
            return True
        concurrency = concurrency or 2
    elif api_mode and _is_hitl_dataset(dataset_name):
        # Real MCP per example (approve branch creates a real case) → serialize
        # and honor --limit so a smoke run can hit just one example.
        data = _load_limited_examples(dataset_name, limit, seed)
        if not data:
            print("[eval] No HITL examples found — nothing to run.")
            return True
        concurrency = concurrency or 1
    elif _is_multiturn_dataset(dataset_name):
        # Each example replays several turns on its own thread → honor --limit
        # for smoke runs; modest cross-conversation concurrency.
        data = _load_limited_examples(dataset_name, limit, seed)
        if not data:
            print("[eval] No multi-turn examples found — nothing to run.")
            return True
        concurrency = concurrency or 3
    else:
        data = dataset_name
        concurrency = concurrency or 5
    print(f"[eval] Max concurrency: {concurrency}")

    async def _run_and_collect():
        # aevaluate uses LANGCHAIN_PROJECT from env; override temporarily so
        # all eval traces land in EVAL_PROJECT rather than the app project.
        _prev_project = os.environ.get("LANGCHAIN_PROJECT")
        os.environ["LANGCHAIN_PROJECT"] = EVAL_PROJECT
        try:
            experiment = await aevaluate(
                target,
                data=data,
                evaluators=evaluators,
                experiment_prefix=prefix,
                max_concurrency=concurrency,
            )
            collected = []
            async for result in experiment:
                collected.append(result)
            return collected
        finally:
            if _prev_project is None:
                os.environ.pop("LANGCHAIN_PROJECT", None)
            else:
                os.environ["LANGCHAIN_PROJECT"] = _prev_project

    results = asyncio.run(_run_and_collect())

    return _print_summary(results)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local agent evaluation.")
    parser.add_argument(
        "--dataset",
        default=DEFAULT_DATASET,
        help=f"LangSmith dataset name (default: {DEFAULT_DATASET})",
    )
    parser.add_argument(
        "--known-bad",
        action="store_true",
        help="Also run the known-bad regression dataset after the main eval.",
    )
    parser.add_argument(
        "--api",
        action="store_true",
        help="Run evals through the FastAPI endpoint (same path as UI). Requires --session-cookie.",
    )
    parser.add_argument(
        "--api-url",
        default=os.environ.get("EVAL_API_URL", DEFAULT_EVAL_API_URL),
        help=f"Deployed API URL for fetching user context (default: {DEFAULT_EVAL_API_URL})",
    )
    parser.add_argument(
        "--session-cookie",
        default=os.environ.get("EVAL_SESSION_COOKIE"),
        help="okta1_session cookie value for authenticating with the deployed API",
    )
    parser.add_argument(
        "--evaluators",
        nargs="+",
        help="Run only evaluators whose name contains one of these strings (e.g. --evaluators correctness)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Cap the number of examples run to a random subset of this size "
             "(real-MCP datasets — ticket, hitl, multi-turn. Use --limit 1 "
             "to smoke a single example before a full run that creates real tickets). "
             "The subset is reproducible for a given --seed.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Random seed for --limit's example sampling (default: {DEFAULT_SEED}). "
             "Vary it to draw a different random subset of the same size.",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=None,
        help="Max concurrent examples (default: 5 for standard datasets, 2 for ticket). "
             "Raise to finish large runs inside the ~60-min auth-token window.",
    )
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="On --api, resume past HITL interrupts (ask_user / tool_approval) with an "
             "approval so the agent yields a real answer instead of an empty paused one. "
             "Do NOT use for ambiguous-evals (clarification is the expected behavior there).",
    )
    args = parser.parse_args()

    try:
        passed = run_eval(
            args.dataset,
            api_mode=args.api,
            api_url=args.api_url,
            session_cookie=args.session_cookie,
            only_evaluators=args.evaluators,
            limit=args.limit,
            seed=args.seed,
            concurrency=args.concurrency,
            auto_approve=args.auto_approve,
        )

        # Auto-run the trajectory companion only for the default dataset.
        # For custom datasets (Phase 2, ad-hoc), users should specify
        # the exact dataset — no implicit companion run.
        if args.dataset == DEFAULT_DATASET:
            print("\n>>> Running trajectory dataset (routing-sanity)...")
            traj_passed = run_eval(
                TRAJECTORY_DATASET,
                api_mode=args.api,
                api_url=args.api_url,
                session_cookie=args.session_cookie,
            )
            if not traj_passed:
                passed = False

        if args.known_bad:
            print("\n>>> Running known-bad regression dataset...")
            kb_passed = run_eval(
                "known-bad",
                api_mode=args.api,
                api_url=args.api_url,
                session_cookie=args.session_cookie,
            )
            # known-bad is informational — don't fail the run, just report
            if not kb_passed:
                print("[known-bad] Some known-bad regressions detected (expected).")
        sys.exit(0 if passed else 1)
    except KeyboardInterrupt:
        print("\n[eval] Interrupted.")
        sys.exit(130)
    except Exception as exc:
        print(f"\n[eval] Infrastructure error: {exc}")
        sys.exit(2)


if __name__ == "__main__":
    main()
