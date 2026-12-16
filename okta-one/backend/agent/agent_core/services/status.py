"""
Status Emitter - Streams real-time thinking steps to the client.

Output mechanism:
  push_ui_message — persistent thinking block via push_thinking_step()
    Stored in state["ui"] as a SINGLE UI message with accumulated steps.
    Does NOT pollute the messages list — no AI/TOOL card noise.

Thinking-step pattern:
  All thinking steps are accumulated into ONE UI message (constant ID).
  Each call to push_thinking_step() appends to the steps list and
  re-pushes the same UI message, replacing the previous version.
  Result: a single "Agent Thinking" block with full step history,
  like Claude/Gemini thinking indicators.

Design notes (parallel branch isolation):
  LangGraph spawns a fresh asyncio task for each node invocation from the
  parent's context — so ContextVar mutations inside one node do NOT persist
  to the next node. We therefore use a module-level dict keyed by
  (run_id, message_id) to accumulate steps across node boundaries.

  The run_id comes from the LangGraph config (a UUID per run invocation),
  which LangGraph re-injects into each node's config. This guarantees
  uniqueness across concurrent requests without any locking, because each
  key also carries the message_id (branch-specific for parallel skills,
  THINKING_MESSAGE_ID for the outer graph).

  Cleanup: setup node calls reset_thinking_steps() at the start of every
  turn, which drops all keys for the current run_id.
"""
import itertools
import threading
from typing import Optional

from observability import get_logger

logger = get_logger(__name__)


# ── Constants ────────────────────────────────────────────────────────────────
# Default UI message ID used by the outer graph (setup, reasoner, postprocess).
THINKING_MESSAGE_ID = "agent-thinking-steps"


def team_label(category_name: Optional[str]) -> str:
    """Render a skill's owning category as the team name a user recognizes.

    Thinking steps address the user in terms of *teams*, not internal skills —
    "Checking with Finance team…", never "Checking with EXPENSE". This is the one
    place that mapping happens so the open ("Checking with X…") and the close
    ("Heard back from X") can never drift apart.

    Returns "" when the skill has no category. Callers must treat that as
    "fall back to team-less phrasing" rather than substituting the skill name:
    a slug like "ask-bt" inside a team-shaped sentence reads as a bug to the
    user, and no category_name values are seeded today, so this is the common
    path rather than an edge case.
    """
    domain = (category_name or "").strip()
    if not domain:
        return ""
    # Don't produce "People team team" when the category already says it.
    return domain if domain.lower().endswith("team") else f"{domain} team"

# ── Run-scoped step accumulators ─────────────────────────────────────────────
# Key: "{run_id}:{message_id}"   Value: list of {"node": str, "text": str, "_seq": int}
# Thread-safe: we only append to lists and replace dict entries atomically.
_step_accumulators: dict[str, list[dict]] = {}
_registry_lock = threading.Lock()

# Monotonic counter for chronological ordering across parallel branches.
# Each step gets a unique _seq so get_all_thinking_steps() can interleave
# steps from multiple message IDs in the exact order they were pushed.
_seq_counter = itertools.count()


def _get_run_id() -> str:
    """Return the current LangGraph run_id (empty string if unavailable)."""
    try:
        from langgraph.config import get_config
        return str(get_config().get("run_id") or "")
    except Exception:
        return ""


def _accumulator_key(run_id: str, message_id: str) -> str:
    return f"{run_id}:{message_id}"


def reset_thinking_steps() -> None:
    """Clear all step accumulators for the current run.

    Call at the start of each turn (setup node) so stale steps from the
    previous turn don't bleed into the new one.
    """
    run_id = _get_run_id()
    prefix = f"{run_id}:"
    with _registry_lock:
        stale = [k for k in _step_accumulators if k.startswith(prefix)]
        for k in stale:
            del _step_accumulators[k]


def get_thinking_steps(message_id: str = THINKING_MESSAGE_ID) -> list[dict]:
    """Return a snapshot of accumulated thinking steps for the given message_id.

    Used by PostprocessNode to persist the status trail in
    ``AIMessage.response_metadata`` so it survives in conversation history.
    """
    run_id = _get_run_id()
    key = _accumulator_key(run_id, message_id)
    with _registry_lock:
        return list(_step_accumulators.get(key, []))


def get_all_thinking_steps() -> list[dict]:
    """Return ALL accumulated thinking steps for the current run across all message IDs.

    Unlike get_thinking_steps() which only returns steps for one message_id,
    this collects steps from all branches (outer graph + parallel skill branches).
    Steps are sorted by their internal ``_seq`` counter so they appear in the
    exact chronological order they were pushed — even when interleaved across
    parallel branches. The ``_seq`` key is stripped from the returned dicts.

    Used by PostprocessNode to persist the complete status trail in
    ``AIMessage.response_metadata`` and to push a consolidated UI message.
    """
    run_id = _get_run_id()
    prefix = f"{run_id}:"
    with _registry_lock:
        all_steps = []
        for key, steps in _step_accumulators.items():
            if key.startswith(prefix):
                all_steps.extend(steps)
        # Sort by insertion order across all branches
        all_steps.sort(key=lambda s: s.get("_seq", 0))
        # Strip internal _seq before returning to consumers
        return [{k: v for k, v in s.items() if k != "_seq"} for s in all_steps]


def get_branch_message_ids() -> list[str]:
    """Return all branch-specific message IDs for the current run.

    Returns message IDs excluding THINKING_MESSAGE_ID (the outer-graph default).
    Used by PostprocessNode to neutralize per-branch UI entries after
    consolidating all steps into the single THINKING_MESSAGE_ID card.
    """
    run_id = _get_run_id()
    prefix = f"{run_id}:"
    with _registry_lock:
        ids = []
        for key in _step_accumulators:
            if key.startswith(prefix):
                msg_id = key[len(prefix):]
                if msg_id != THINKING_MESSAGE_ID:
                    ids.append(msg_id)
        return ids


def push_thinking_step(
    node: str,
    status: str,
    *,
    message_id: str = THINKING_MESSAGE_ID,
) -> None:
    """Append a step to the persistent thinking block and re-push the UI message.

    Steps accumulate in a run-scoped module-level dict keyed by
    (run_id, message_id) so they persist across LangGraph node boundaries.
    Parallel skill branches each use a distinct message_id (injected by the
    Send payload via state["_thinking_message_id"]) giving the client a
    separate "Agent Thinking" card per parallel skill.

    Args:
        node:       Graph node name (e.g. "load_skill", "retrieval_executor")
        status:     Human-readable step text shown to the user
        message_id: UI message ID for this step's card. Outer-graph nodes use
                    the default (THINKING_MESSAGE_ID). Subgraph nodes should
                    pass ``state.get("_thinking_message_id") or THINKING_MESSAGE_ID``.
    """
    run_id = _get_run_id()
    key = _accumulator_key(run_id, message_id)

    with _registry_lock:
        steps = _step_accumulators.setdefault(key, [])
        steps.append({"node": node, "text": status, "_seq": next(_seq_counter)})
        # Snapshot strips _seq for the per-branch streaming push (clients don't need it)
        snapshot = [{k: v for k, v in s.items() if k != "_seq"} for s in steps]

    try:
        from langgraph.graph.ui import push_ui_message

        push_ui_message(
            name="thinking",
            props={"steps": snapshot},
            id=message_id,
        )
    except LookupError:
        # No stream context (unit tests, non-streaming invocations)
        logger.debug("push_ui_message not available (no stream context)")
    except Exception as exc:
        logger.warning(f"push_ui_message error: {exc!r}")

