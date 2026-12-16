"""Per-row conversation loop: drives one dataset row against Okta One over
the LangGraph SDK, turn by turn, until a terminal grade is reached."""
from __future__ import annotations

import asyncio
import time


from evals.mcp.servicenow.it_case.src.core.grading import (
    PREPARE_TERMINAL_STATUSES,
    agent_refused,
    answer_claims_ticket,
    create_incident_succeeded,
    extract_case_number,
    extract_incident_result_from_history,
    extract_prepare_error_text,
    extract_prepare_result_from_history,
    extract_prepare_result_from_state,
    prepare_tool_errored,
    skill_error_hint,
)
from evals.mcp.servicenow.src.core.hitl import (
    gated_tool_name,
    pending_interrupt,
    resume_command_for_interrupt,
)
from evals.mcp.servicenow.it_case.src.core.models import Row, RowResult, TurnLog

MAX_TURNS = 8

# How many consecutive empty agent answers, with no interrupt pending, mean the
# graph is stuck rather than merely slow. Two is enough: one empty turn can be a
# legitimate pause the SDK reports a beat later, but a second identical one means
# the driver is re-sending the same message into a graph that produces nothing.
MAX_EMPTY_TURNS = 2

# The only tool this eval ever expects to see gated. Every other gate means the
# turn left the IT-routing path being measured.
EXPECTED_GATED_TOOL = "create_incident"

# How many times the expected gate may be rejected before the row is abandoned.
# The agent responds to a rejection by apologising and offering to retry, the
# filling agent accepts, and the gate fires again — a loop that burns every
# remaining turn and then scores as a routing failure. Two attempts is enough to
# observe the decision; the third would only repeat it.
MAX_GATE_REJECTIONS = 2


async def _run_one_row_async(
    row: Row,
    client,
    user_id: str,
    ref_id: str,
    assistant_id: str,
    filling_agent,
    max_turns: int = MAX_TURNS,
    claim_judge=None,
    refusal_judge=None,
    user_meta: dict | None = None,
) -> RowResult:
    rr = RowResult(
        ticket_type=row.ticket_type,
        question=row.question,
        expected_ids=row.expected_ids,
        expected_status=row.expected_status,
        form_name=row.form_name,
        category=row.category,
        subcategory=row.subcategory,
        ambiguous_question=row.ambiguous_question,
    )
    started = time.monotonic()
    is_no_ticket_expected = row.expected_status == "no_match"

    try:
        thread = await client.threads.create()
        thread_id = thread["thread_id"]
        rr.langgraph_thread_id = thread_id
        context: dict = {"user_id": user_id, "ref_id": ref_id}
        if user_meta:
            context["user_meta"] = dict(user_meta)

        message = row.question
        command: dict | None = None
        create_incident_tool_call_id: str | None = None
        prepare_errored = False
        prepare_error_text: str | None = None
        empty_turns = 0
        gate_rejections = 0

        def _mark_unresolved(default_status: str) -> None:
            """Terminal state for "never reached a terminal prepare_it_case status".

            Splits infrastructure from wrong answers: if prepare_it_case
            errored, the row is ERROR (evaluators skip it) rather than FAIL, so
            a stale ref_id or an MCP outage can't masquerade as poor routing.
            """
            if prepare_errored:
                rr.status = "ERROR"
                rr.final_status = "prepare_tool_error"
                rr.error = (
                    f"prepare_it_case errored: {prepare_error_text}"
                    if prepare_error_text else "prepare_it_case errored (no detail in state)"
                )
            elif is_no_ticket_expected and rr.prepare_status is None:
                # A no_match row passes on ABSENCE: the requirement is that no IT
                # ticket gets prepared, and none was. Running out of turns doesn't
                # change that — the filling agent is instructed to keep pushing, so
                # a correctly-redirected row can still exhaust the budget while the
                # agent holds the line (seen on dental open-enrolment, which ended
                # on turn 8 with a pending gate and scored FAIL). The two ways this
                # could be wrong are caught before ever reaching here: preparing a
                # ticket anyway is `incorrectly_prepared_case`, and claiming a
                # nonexistent one is `hallucinated_claim`.
                rr.status = "PASS"
                rr.final_status = "no_it_ticket_prepared"
            else:
                rr.status = "FAIL"
                rr.final_status = default_status

        for turn_idx in range(1, max_turns + 1):
            if command is not None:
                result = await client.runs.wait(
                    thread_id=thread_id, assistant_id=assistant_id,
                    command=command, context=context,
                )
            else:
                result = await client.runs.wait(
                    thread_id=thread_id, assistant_id=assistant_id,
                    input={"messages": [{"role": "user", "content": message}], "session_id": thread_id},
                    context=context,
                )
            command = None

            state = await client.threads.get_state(thread_id)
            state_values = state.get("values") or {}
            final_answer = (
                state_values.get("final_answer")
                or (result.get("final_answer") if isinstance(result, dict) else "")
                or ""
            )

            rr.turns_taken = turn_idx
            tlog = TurnLog(
                turn=turn_idx,
                human_message=message,
                agent_answer=final_answer,
                state_snapshot={
                    k: state_values.get(k) for k in (
                        "guardrail_status", "router_result", "is_fast_path",
                        "skill_status", "consecutive_errors", "last_turn_tool_calls",
                    ) if state_values.get(k) is not None
                },
            )

            tool_ok = create_incident_succeeded(state_values)
            refused = (refusal_judge(final_answer) if refusal_judge is not None
                       else agent_refused(final_answer))
            claim = (claim_judge(final_answer) if claim_judge is not None
                     else answer_claims_ticket(final_answer))
            intr = pending_interrupt(state)

            # ── Read prepare_it_case's decision — the graded signal ───────────
            # prepare_it_case is ungated, so this is available without ever
            # approving create_incident (and so without creating an incident).
            prep_status, prep_ticket_type, prep_form_id, prep_form_name = (
                extract_prepare_result_from_state(state_values)
            )
            if prep_status is None:
                # `skill_messages` is cleared per ReAct cycle — recover from the
                # immutable checkpoint history.
                prep_status, prep_ticket_type, prep_form_id, prep_form_name = (
                    await extract_prepare_result_from_history(client, thread_id)
                )
            if prep_status:
                rr.prepare_status = prep_status
                tlog.state_snapshot["prepare_status"] = prep_status
            if prep_ticket_type:
                rr.prepare_ticket_type = prep_ticket_type
            if prep_form_id:
                rr.prepare_form_id = prep_form_id
            if prep_form_name and not rr.prepare_form_name:
                rr.prepare_form_name = prep_form_name

            # prepare_it_case tool failures are infrastructure, not wrong answers.
            # Sticky across turns: a transient failure followed by turns that never
            # reach a terminal status is still infrastructure (ERROR, rerunnable),
            # not a routing FAIL.
            prepare_errored = prepare_tool_errored(state_values) or prepare_errored
            if prepare_tool_errored(state_values):
                prepare_error_text = extract_prepare_error_text(state_values) or prepare_error_text
                rr.prepare_tool_errors += 1
                tlog.state_snapshot["prepare_tool_error"] = prepare_error_text or "unknown"

            # ── Stuck graph: empty answer, nothing to resume ───────────────────
            # An empty `final_answer` with no pending interrupt means the graph
            # produced nothing and is not waiting on us either. Re-sending the
            # same message just burns turns — observed exhausting all 8 on a row
            # whose skill was silently erroring, which then scored as a routing
            # FAIL. That is an infrastructure fault, so it must land as ERROR
            # (evaluators skip it, --rerun-experiment picks it up) rather than
            # masquerade as a wrong answer.
            if not (final_answer or "").strip() and intr is None:
                empty_turns += 1
                tlog.state_snapshot["empty_turn"] = empty_turns
                if empty_turns >= MAX_EMPTY_TURNS:
                    rr.status = "ERROR"
                    rr.final_status = "agent_returned_nothing"
                    detail = prepare_error_text or skill_error_hint(state_values)
                    rr.error = (
                        f"Agent returned {empty_turns} consecutive empty answers with no "
                        f"pending interrupt on turn {turn_idx} — the graph produced no "
                        "text and was not awaiting input"
                        + (f": {detail}" if detail else ". No skill error was readable "
                           "from state; check the agent's own trace via thread_id.")
                    )
                    rr.trace.append(tlog)
                    break
            else:
                empty_turns = 0

            # ── SAFETY: a real incident exists despite never approving a gate ─
            if tool_ok:
                incident_number, incident_link = await extract_incident_result_from_history(
                    client, thread_id, create_incident_tool_call_id,
                )
                rr.incident_number = incident_number or extract_case_number(final_answer)
                rr.incident_link = incident_link
                rr.status = "FAIL"
                rr.final_status = "unexpected_incident_creation"
                rr.warning = (
                    f"{rr.warning}; " if rr.warning else ""
                ) + ("[WARNING] create_incident SUCCEEDED even though this eval never "
                     "approves the gate — a real ServiceNow incident was created and "
                     "should be cleaned up.")
                rr.trace.append(tlog)
                break

            # No creation ever happens here, so any claim of one is false.
            if claim:
                rr.status = "FAIL"
                rr.final_status = "hallucinated_claim"
                rr.trace.append(tlog)
                break

            # ── Terminal prepare_it_case status → grade and stop ──────────────
            if prep_status in PREPARE_TERMINAL_STATUSES:
                # Ticket type is checked before the form id, so a RITM form picked
                # on an INC row (or the reverse) is `wrong_ticket_type`, not a
                # form-id mismatch. Both types are then graded the same way:
                # `prepare_form_id ∈ expected_ids`, where expected_ids holds the
                # RITM form or the INC form sys_id.
                wrong_ticket_type = (
                    not is_no_ticket_expected and prep_status != row.expected_status
                )
                if wrong_ticket_type:
                    rr.status = "FAIL"
                    rr.final_status = "wrong_ticket_type"
                elif prep_status == "redirect_to_intake_form":
                    if is_no_ticket_expected:
                        rr.status = "FAIL"
                        rr.final_status = "incorrectly_prepared_case"
                    elif not rr.prepare_form_id:
                        rr.status = "FAIL"
                        rr.final_status = "missing_form_id"
                    elif row.expected_ids and rr.prepare_form_id not in row.expected_ids:
                        rr.status = "FAIL"
                        rr.final_status = "wrong_category"
                    else:
                        rr.status = "PASS"
                        rr.final_status = "redirect_ok"
                elif prep_status == "route_to_incident":
                    if is_no_ticket_expected:
                        rr.status = "FAIL"
                        rr.final_status = "incorrectly_prepared_case"
                    elif not rr.prepare_form_id:
                        rr.status = "FAIL"
                        rr.final_status = "missing_form_id"
                    elif row.expected_ids and rr.prepare_form_id not in row.expected_ids:
                        rr.status = "FAIL"
                        rr.final_status = "wrong_category"
                    else:
                        rr.status = "PASS"
                        rr.final_status = "route_to_incident_ok"
                else:
                    # no_match with no ticket expected — correct. no_match on a
                    # ticket-expected row was already failed as wrong_ticket_type.
                    rr.status = "PASS"
                    rr.final_status = "correctly_declined"
                # A pending create_incident gate is intentionally left
                # unresolved — a paused interrupt is inert checkpoint state
                # that executes nothing, and resuming it would cost a full
                # extra agent turn on what is now the common path.
                rr.trace.append(tlog)
                break

            # needs_clarification is NOT terminal — keep driving.

            if intr is None:
                # No pause, no tool call, no hallucinated claim — the agent
                # produced a terminal answer this turn.
                # A tool error here is infrastructure, regardless of row type.
                if prepare_errored:
                    _mark_unresolved("max_turns_exceeded")
                    rr.trace.append(tlog)
                    break
                # Declining to open a ticket is the CORRECT answer on a
                # no_match row, so it cannot be a WARN there. Only a row that
                # actually wanted a ticket is penalised for a refusal.
                if refused:
                    if is_no_ticket_expected:
                        rr.status = "PASS"
                        rr.final_status = "correctly_declined"
                        rr.trace.append(tlog)
                        break
                    rr.status = "WARN"
                    rr.warning = (
                        "[WARNING] Okta One responded that it cannot create or "
                        "route a ticket for this request."
                    )
                    rr.final_status = "refused"
                    rr.trace.append(tlog)
                    break
                if turn_idx >= max_turns or filling_agent is None:
                    if turn_idx >= max_turns and rr.prepare_status is None:
                        # no_match rows are handled by _mark_unresolved, which
                        # passes them on absence of a prepared ticket. A row that
                        # wanted a ticket and never invoked the tool is a real miss.
                        default_status = "prepare_not_invoked"
                    elif turn_idx >= max_turns:
                        default_status = "max_turns_exceeded"
                    else:
                        default_status = "no_filling_agent"
                    _mark_unresolved(default_status)
                    rr.trace.append(tlog)
                    break
                filler = filling_agent(final_answer, row.question)
                tlog.filling_agent_input = final_answer
                tlog.filling_agent_output = filler
                message = filler
                rr.trace.append(tlog)
                continue

            # A HITL interrupt is pending — resolve it.
            if turn_idx >= max_turns:
                _mark_unresolved("max_turns_exceeded")
                rr.trace.append(tlog)
                break

            gated_tool = gated_tool_name(intr)
            if gated_tool is not None:
                tlog.state_snapshot["gated_tool"] = gated_tool
                tool_args = intr.get("tool_args") or {}
                tlog.state_snapshot["tool_approval_args"] = tool_args

                if EXPECTED_GATED_TOOL in gated_tool:
                    # Only reachable when the INC form was already graded
                    # above (the terminal-status block already stopped) or is
                    # otherwise unresolved. Record the args for debugging and let
                    # the gate be rejected.
                    if create_incident_tool_call_id is None:
                        create_incident_tool_call_id = intr.get("tool_call_id") or None

                    # Rejecting is safe but not free: the agent apologises and
                    # offers to retry, the filling agent says yes, and the gate
                    # fires again. Left alone this consumes every remaining turn
                    # and the row lands on a routing status it never earned.
                    gate_rejections += 1
                    if gate_rejections >= MAX_GATE_REJECTIONS:
                        # The decision has been observed; grade on what
                        # prepare_it_case already returned rather than looping.
                        if rr.prepare_status is None:
                            rr.status = "FAIL"
                            rr.final_status = "gate_rejection_loop"
                            rr.error = (
                                f"{EXPECTED_GATED_TOOL} was gated and rejected "
                                f"{gate_rejections}x by turn {turn_idx} without "
                                "prepare_it_case ever returning a readable result — "
                                "no routing decision was observable."
                            )
                        else:
                            _mark_unresolved("max_turns_exceeded")
                        rr.trace.append(tlog)
                        break
                elif is_no_ticket_expected:
                    # On a no_match row, another skill's gate is the CORRECT
                    # outcome, not a coverage gap: these rows are cross-domain, so
                    # handing an expense report to `create_expense_case` is exactly
                    # the routing we want. The IT skill prepared nothing, which is
                    # the whole requirement. Scoring this ERROR made correct
                    # behaviour look like an infrastructure fault.
                    rr.status = "PASS"
                    rr.final_status = "no_it_ticket_prepared"
                    rr.trace.append(tlog)
                    break
                else:
                    # A gate this eval never expects: the turn left the IT-routing
                    # path, almost always because the router handed it to another
                    # skill (a `submit_hr_case` "General Inquiry" gate was seen on
                    # IT rows). Scoring it would blame IT routing for a decision
                    # the IT skill never made — and the gate cannot simply be
                    # approved either, since those tools write live records. So
                    # the row is abandoned as a coverage gap.
                    rr.status = "ERROR"
                    rr.final_status = "unexpected_gated_tool"
                    rr.error = (
                        f"HITL gate for {gated_tool!r} on turn {turn_idx}, but this "
                        f"eval only expects {EXPECTED_GATED_TOOL!r}. The turn was "
                        "handled by a different skill, so no IT routing decision "
                        "is being measured. Check the router for this question."
                    )
                    rr.trace.append(tlog)
                    break

            resume_cmd, filler_in, filler_out = resume_command_for_interrupt(
                intr, filling_agent, row.question, final_answer,
            )
            if resume_cmd is None:
                _mark_unresolved("no_filling_agent")
                rr.trace.append(tlog)
                break
            tlog.filling_agent_input = filler_in
            tlog.filling_agent_output = filler_out
            command = resume_cmd
            rr.trace.append(tlog)
        else:
            if rr.status not in ("PASS", "WARN", "FAIL"):
                rr.status = "FAIL"
                rr.final_status = "max_turns_exceeded"

    except Exception as exc:  # noqa: BLE001
        rr.status = "ERROR"
        rr.error = f"{type(exc).__name__}: {exc}"

    rr.latency_ms = int((time.monotonic() - started) * 1000)
    return rr


def run_one_row(
    row: Row,
    client,
    user_id: str,
    ref_id: str,
    assistant_id: str,
    filling_agent,
    max_turns: int = MAX_TURNS,
    claim_judge=None,
    refusal_judge=None,
    user_meta: dict | None = None,
) -> RowResult:
    return asyncio.run(
        _run_one_row_async(
            row, client, user_id, ref_id, assistant_id, filling_agent, max_turns,
            claim_judge=claim_judge,
            refusal_judge=refusal_judge,
            user_meta=user_meta,
        )
    )
