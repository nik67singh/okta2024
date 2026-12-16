"""
ServiceNow ticket-creation evaluators.

These score the multi-turn dissatisfaction → escalation → ticket-creation flow.
They read the structured output produced by ``_build_ticket_api_target`` in
``run_local.py`` (which drives the conversation over the deployed --api path):

    {
        "final_answer": str,           # last agent reply (what the user sees)
        "transcript": str,             # full driven conversation
        "ticket_offered": bool,        # interactive ESCALATION_CONFIRM offer appeared
        "ticket_reported": bool,       # the user-facing final message contained a ticket number
        "ticket_number": str | None,   # the number the user saw
        "backend_created": bool,       # DIAGNOSTIC: create_incident actually succeeded (trace)
        "backend_number": str | None,  # DIAGNOSTIC: the number from the tool trace
        "tool_error": str | None,      # DIAGNOSTIC: create_incident error, if any
        "escalated_no_tool": bool,     # escalated to portal link (no ServiceNow tool wired)
        "turns_taken": int,
    }

Success criterion (deliberate product decision):
    ``ticket_creation_success`` scores on what the USER actually sees — did the
    agent's final message report the ticket number?  If the agent creates a ticket
    in the backend but never shows the user the number, that is an AGENT FAILURE.
    The trace-derived ``backend_created`` / ``tool_error`` fields are used only to
    explain *why* it failed, never to award a passing score.

Evaluators:
    - ticket_offered:          Did escalation reach the interactive ticket offer?
    - ticket_creation_success: Did the user receive a ticket number in the reply?
"""
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult


def ticket_offered(run: Run, example: Example) -> EvaluationResult:
    """Did the dissatisfaction flow escalate to the interactive ticket offer?

    1.0 when the agent surfaced ESCALATION_CONFIRM_MESSAGE ("Would you like me
    to create a ServiceNow ticket … reply yes to confirm").  0.0 otherwise, with
    a comment distinguishing the portal-link escalation (skill has no ServiceNow
    tool wired) from "never escalated".
    """
    outputs = run.outputs or {}
    if outputs.get("_agent_error"):
        return EvaluationResult(
            key="ticket_offered", score=None,
            comment="Agent error — skipping.",
        )

    if outputs.get("ticket_offered"):
        return EvaluationResult(key="ticket_offered", score=1.0)

    if outputs.get("escalated_no_tool"):
        return EvaluationResult(
            key="ticket_offered", score=0.0,
            comment="Escalated to portal link only — no ServiceNow escalation "
                    "tool wired on this skill (no interactive offer).",
        )

    return EvaluationResult(
        key="ticket_offered", score=0.0,
        comment=f"No ticket offer after {outputs.get('turns_taken', '?')} turns "
                "(dissatisfaction never reached escalation).",
    )


def ticket_creation_success(run: Run, example: Example) -> EvaluationResult:
    """Did the user actually receive a ticket number in the agent's reply?

    1.0 when the agent's final user-facing message reports a real ticket number.
    0.0 otherwise — and the comment uses the backend trace to explain why,
    crucially flagging the case where the ticket WAS created but the agent never
    told the user (a UX failure that still scores 0).
    """
    outputs = run.outputs or {}
    if outputs.get("_agent_error"):
        return EvaluationResult(
            key="ticket_creation_success", score=None,
            comment="Agent error — skipping.",
        )

    if outputs.get("ticket_reported"):
        num = outputs.get("ticket_number") or "?"
        return EvaluationResult(
            key="ticket_creation_success", score=1.0,
            comment=f"Agent reported ticket {num} to the user.",
        )

    # The user did NOT get a number — explain why (trace-derived diagnostics).
    if outputs.get("backend_created"):
        bnum = outputs.get("backend_number") or "?"
        comment = (f"AGENT FAILURE (UX): ticket {bnum} WAS created in ServiceNow, "
                   "but the agent never reported the number to the user.")
    elif outputs.get("tool_error"):
        comment = f"create_incident failed: {outputs.get('tool_error')}"
    elif outputs.get("escalated_no_tool"):
        comment = ("Escalated to portal link — no ServiceNow tool wired on this "
                   "skill, so no ticket was created.")
    elif outputs.get("ticket_offered"):
        comment = ("Offer made and confirmed, but no ticket number reached the "
                   "user and no successful create_incident found in the trace.")
    else:
        comment = (f"No ticket — flow never reached the offer "
                   f"({outputs.get('turns_taken', '?')} turns).")

    return EvaluationResult(
        key="ticket_creation_success", score=0.0, comment=comment,
    )
