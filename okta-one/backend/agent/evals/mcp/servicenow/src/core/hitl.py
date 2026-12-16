"""Non-interactive HITL interrupt handling — mirrors evals/chat.py's
pending_interrupt, but auto-decides instead of prompting a human."""
from __future__ import annotations


def _interrupt_value(intr) -> dict | None:
    if isinstance(intr, dict):
        val = intr.get("value")
    else:
        val = getattr(intr, "value", None)
    return val if isinstance(val, dict) else None


def pending_interrupt(state: dict) -> dict | None:
    """Return the payload of a pending HITL interrupt from a get_state() result."""
    interrupts = state.get("interrupts")
    if isinstance(interrupts, dict):
        for lst in interrupts.values():
            if lst:
                val = _interrupt_value(lst[0])
                if val:
                    return val
    elif isinstance(interrupts, list) and interrupts:
        val = _interrupt_value(interrupts[0])
        if val:
            return val
    for task in state.get("tasks", []) or []:
        tints = task.get("interrupts") if isinstance(task, dict) else None
        if tints:
            val = _interrupt_value(tints[0])
            if val:
                return val
    return None


def gated_tool_name(intr: dict) -> str | None:
    """Name of the tool a ``tool_approval`` interrupt is gating, if any.

    Callers use this to tell an *expected* gate — the one write tool their case
    deliberately never approves — from an unexpected one. An unexpected gate
    means the conversation left the path the eval is measuring (usually because
    the router handed the turn to a different skill), which is a coverage gap to
    report, not a routing verdict to score.
    """
    if intr.get("type") != "tool_approval":
        return None
    name = intr.get("tool_name")
    return str(name) if name else None


def resume_command_for_interrupt(
    intr: dict, filling_agent, question: str, last_answer: str,
    oracle_answer: str | None = None,
) -> tuple[dict | None, str | None, str | None]:
    """Auto-resolve a pending interrupt.

    tool_approval is **always REJECTED**, on every row and for every tool. Each
    case's eval grades its own "prepare" tool's decision, a signal fully
    available before the case's gated write tool (e.g. submit_hr_case,
    create_incident) ever runs, so approving buys no grading signal.

    Rejecting unconditionally is a *safety* property, not a policy convenience:
    the gated tools across this deployment include ``submit_hr_case``,
    ``create_expense_case``, ``enter_time_off`` and ``change_home_address``, all
    of which write live records. A driver that approved whatever gate it happened
    to encounter — including one reached only because the router picked a
    different skill — would mutate real data on rows that were merely mis-routed.
    So the decision here never varies; callers that care *which* tool was gated
    use :func:`gated_tool_name` to decide whether to keep driving or to stop and
    report, and must not resume with "approve" instead.

    ask_user / clarification pauses are answered by `oracle_answer` when the caller
    resolved the pause from prepare_hr_case's option list (see
    `clarification_oracle`), and otherwise by the Bedrock filling agent.

    Returns (command, filling_agent_input, filling_agent_output). command is
    None when an ask_user/clarification pause can't be answered (no filling agent).
    """
    tool_call_id = intr.get("tool_call_id", "")
    if intr.get("type") == "tool_approval":
        return {"resume": {"decision": "reject", "tool_call_id": tool_call_id}}, None, None

    prompt_text = intr.get("question") or last_answer

    if oracle_answer is not None:
        return ({"resume": {"answer": oracle_answer, "tool_call_id": tool_call_id}},
                prompt_text, oracle_answer)

    if filling_agent is None:
        return None, None, None

    answer = filling_agent(prompt_text, question)
    return {"resume": {"answer": answer, "tool_call_id": tool_call_id}}, prompt_text, answer
