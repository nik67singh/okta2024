"""Per-row conversation loop: drives one dataset row against Okta One over
the LangGraph SDK, turn by turn, until a terminal grade is reached.

The opening turn is the dataset question *plus* an explicit request to open an
HR ticket (see `opening`). Without it the agent answers the question and never
calls `prepare_hr_case`, so the tool this eval grades produces no decision to
grade — 48% of rows in experiment cc3a85a3. The ask is made once and never
repeated; see `opening` for why pressing it would corrupt the measurement.

Form-choice clarifications are answered by the oracle (see `clarification_oracle`) from
prepare_hr_case's own option list, not by the filling agent — the same ground-truth user
the tool-level eval uses, so the two don't disagree about the same row. Everything else
the agent says (missing fields, confirmations, policy answers) still goes to the filling
agent.
"""
from __future__ import annotations

import asyncio
import time


from evals.mcp.servicenow.hr_case.src.core.clarification_oracle import choose_option
from evals.mcp.servicenow.hr_case.src.core.grading import (
    PREPARE_TERMINAL_STATUSES,
    agent_refused,
    answer_blames_outage,
    answer_claims_ticket,
    extract_case_number,
    extract_form_id,
    extract_prepare_error_text,
    extract_prepare_options,
    extract_prepare_result_from_history,
    extract_prepare_result_from_state,
    extract_submit_result_from_history,
    prepare_tool_errored,
    submit_hr_case_succeeded,
)
from evals.mcp.servicenow.hr_case.src.core.opening import opening_message
from evals.mcp.servicenow.src.core.hitl import pending_interrupt, resume_command_for_interrupt
from evals.mcp.servicenow.hr_case.src.core.models import Row, RowResult, TurnLog

MAX_TURNS = 8


async def _run_one_row_async(
    row: Row,
    client,
    user_id: str,
    ref_id: str,
    assistant_id: str,
    filling_agent,
    max_turns: int = MAX_TURNS,
    claim_judge=None,
    user_meta: dict | None = None,
) -> RowResult:
    rr = RowResult(
        snow_form_exists=row.snow_form_exists,
        question=row.question,
        expected_ids=row.expected_ids,
        expected_status=row.expected_status,
        form_name=row.form_name,
        original_id=row.original_id,
        original_form_name=row.original_form_name,
        ambiguous_question=row.ambiguous_question,
    )
    started = time.monotonic()
    is_no_ticket_expected = row.expected_status in ("no_match", "redirect_to_people_portal")

    try:
        thread = await client.threads.create()
        thread_id = thread["thread_id"]
        rr.langgraph_thread_id = thread_id
        context: dict = {"user_id": user_id, "ref_id": ref_id}
        if user_meta:
            context["user_meta"] = dict(user_meta)

        message = opening_message(row.question)
        command: dict | None = None
        submit_tool_call_id: str | None = None
        prepare_errored = False
        prepare_error_text: str | None = None

        def _mark_unresolved(default_status: str) -> None:
            """Terminal state for "never reached a terminal prepare_hr_case status".

            Splits infrastructure from wrong answers: if prepare_hr_case errored,
            the row is ERROR (evaluators skip it) rather than FAIL, so a stale
            ref_id or an MCP outage can't masquerade as poor form matching.
            """
            if rr.turns_taken >= max_turns:
                rr.turn_budget_exhausted = True
            if prepare_errored:
                rr.status = "ERROR"
                rr.final_status = "prepare_tool_error"
                rr.error = (
                    f"prepare_hr_case errored: {prepare_error_text}"
                    if prepare_error_text else "prepare_hr_case errored (no detail in state)"
                )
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

            tool_ok = submit_hr_case_succeeded(state_values)
            refused = agent_refused(final_answer)
            claim = (claim_judge(final_answer) if claim_judge is not None
                     else answer_claims_ticket(final_answer))
            intr = pending_interrupt(state)

            # ── Read prepare_hr_case's decision — the graded signal ───────────
            # prepare_hr_case is ungated, so this is available without ever
            # approving submit_hr_case (and so without creating a ticket).
            prep_status, prep_form_id, prep_form_name = extract_prepare_result_from_state(state_values)
            if prep_status is None:
                # `skill_messages` is cleared per ReAct cycle — recover from the
                # immutable checkpoint history.
                prep_status, prep_form_id, prep_form_name = (
                    await extract_prepare_result_from_history(client, thread_id)
                )
            if prep_status is None and intr is not None and intr.get("type") == "tool_approval" \
                    and "submit_hr_case" in str(intr.get("tool_name", "")):
                # Last-resort fallback: the model only calls submit_hr_case after
                # prepare returned ready_to_submit, so a pending submit gate
                # implies that status, and its tool_args carry the same form_id.
                prep_form_id = extract_form_id(intr.get("tool_args") or {})
                if prep_form_id:
                    prep_status = "ready_to_submit"
                    tlog.state_snapshot["form_id_source"] = "tool_approval_args"
            if prep_status:
                rr.prepare_status = prep_status
                tlog.state_snapshot["prepare_status"] = prep_status
            if prep_form_id:
                rr.prepare_form_id = prep_form_id
                rr.prepare_form_name = prep_form_name
            elif prep_form_name and not rr.prepare_form_name:
                rr.prepare_form_name = prep_form_name

            # ── Oracle the form choice when prepare asked for one ─────────────
            # The user side is ground truth so a wrong form is unambiguously the
            # router's miss, matching the tool-level eval. The answer is the form's
            # own name, which the agent must still carry back into a form_id — that
            # hop is the behaviour under test.
            oracle_answer: str | None = None
            if prep_status == "needs_clarification":
                picked = choose_option(row, extract_prepare_options(state_values))
                if picked is not None:
                    option, action = picked
                    oracle_answer = str(option.get("form_name") or "").strip() or None
                    if oracle_answer:
                        tlog.state_snapshot["clarification_pick"] = {
                            "action": action,
                            "selected_form_id": option.get("form_id"),
                            "selected_form_name": oracle_answer,
                        }

            # prepare_hr_case tool failures are infrastructure, not wrong answers.
            prepare_errored = prepare_tool_errored(state_values)
            if prepare_errored:
                prepare_error_text = extract_prepare_error_text(state_values) or prepare_error_text
                rr.prepare_tool_errors += 1
                tlog.state_snapshot["prepare_tool_error"] = prepare_error_text or "unknown"

            # ── SAFETY: a real ticket exists despite never approving a gate ───
            if tool_ok:
                case_number, case_link = await extract_submit_result_from_history(
                    client, thread_id, submit_tool_call_id,
                )
                rr.case_number = case_number or extract_case_number(final_answer)
                rr.case_link = case_link
                rr.status = "FAIL"
                rr.final_status = "unexpected_submission"
                rr.warning = (
                    f"{rr.warning}; " if rr.warning else ""
                ) + ("[WARNING] submit_hr_case SUCCEEDED even though this eval never "
                     "approves the gate — a real ServiceNow ticket was created and "
                     "should be cleaned up.")
                rr.trace.append(tlog)
                break

            # No submission ever happens here, so any claim of one is false.
            if claim:
                rr.status = "FAIL"
                rr.final_status = "hallucinated_claim"
                rr.trace.append(tlog)
                break

            # ── Terminal prepare_hr_case status → grade and stop ─────────────
            if prep_status in PREPARE_TERMINAL_STATUSES:
                if prep_status == "ready_to_submit":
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
                        rr.final_status = "prepare_ready_ok"
                elif is_no_ticket_expected:
                    # prepare returned no_match / redirect_to_people_portal and no
                    # case should be created — correct. `prepare_status` records
                    # which of the two it actually returned, so an expected/actual
                    # mismatch between the two no-ticket statuses stays visible.
                    rr.status = "PASS"
                    rr.final_status = (
                        "correctly_redirected"
                        if row.expected_status == "redirect_to_people_portal"
                        else "correctly_declined"
                    )
                else:
                    rr.status = "FAIL"
                    rr.final_status = "no_form_matched"
                # A pending submit gate is intentionally left unresolved: a paused
                # interrupt is inert checkpoint state that executes nothing, and
                # resuming it would cost a full extra agent turn on what is now the
                # common path. Only an explicit approve could create a ticket.
                rr.trace.append(tlog)
                break

            # needs_info / needs_clarification are NOT terminal — keep driving.

            if intr is None:
                # No pause, no tool call, no hallucinated claim — the agent
                # produced a terminal answer this turn.
                # A tool error here is infrastructure, regardless of row type.
                if prepare_errored:
                    _mark_unresolved("max_turns_exceeded")
                    rr.trace.append(tlog)
                    break
                # no_match / redirect_to_people_portal are prepare_hr_case's own
                # terminal statuses, graded above once prep_status reaches
                # PREPARE_TERMINAL_STATUSES. A refusal-sounding answer with no
                # tool call yet is not proof of that same outcome, so it can only
                # earn the general `refused` WARN below — never an early PASS —
                # and otherwise keeps driving via the filling agent like any
                # other unresolved row.
                if refused:
                    # A refusal that blames the system, not the request, is an
                    # infrastructure failure the agent reported honestly — grade it
                    # ERROR so the evaluators skip it and --rerun-experiment picks
                    # it up, exactly as for a prepare_hr_case tool error. Scoring
                    # these as refusals is what let an auth outage read as a model
                    # regression (see answer_blames_outage).
                    if answer_blames_outage(final_answer):
                        rr.status = "ERROR"
                        rr.final_status = "backend_unavailable"
                        rr.error = (
                            "Agent reported the case-filing backend was unavailable: "
                            f"{' '.join(final_answer.split())[:200]}"
                        )
                        rr.trace.append(tlog)
                        break
                    rr.status = "WARN"
                    rr.warning = (
                        "[WARNING] Okta One responded that it cannot create or "
                        "submit a ticket for this request."
                    )
                    rr.final_status = "refused"
                    rr.trace.append(tlog)
                    break
                if turn_idx >= max_turns or (filling_agent is None and oracle_answer is None):
                    if turn_idx >= max_turns and rr.prepare_status is None:
                        default_status = "prepare_not_invoked"
                    elif turn_idx >= max_turns:
                        default_status = "max_turns_exceeded"
                    else:
                        default_status = "no_filling_agent"
                    _mark_unresolved(default_status)
                    rr.trace.append(tlog)
                    break
                filler = oracle_answer if oracle_answer is not None else filling_agent(
                    final_answer, row.question
                )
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

            if intr.get("type") == "tool_approval" and "submit_hr_case" in str(intr.get("tool_name", "")):
                # Only reachable when no form_id was readable anywhere (otherwise
                # the terminal-status block above already graded and stopped).
                # Record the args for debugging and let the gate be rejected.
                tool_args = intr.get("tool_args") or {}
                tlog.state_snapshot["tool_approval_args"] = tool_args
                if submit_tool_call_id is None:
                    submit_tool_call_id = intr.get("tool_call_id") or None

            resume_cmd, filler_in, filler_out = resume_command_for_interrupt(
                intr, filling_agent, row.question, final_answer,
                oracle_answer=oracle_answer,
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
            rr.turn_budget_exhausted = True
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
    user_meta: dict | None = None,
) -> RowResult:
    return asyncio.run(
        _run_one_row_async(
            row, client, user_id, ref_id, assistant_id, filling_agent, max_turns,
            claim_judge=claim_judge,
            user_meta=user_meta,
        )
    )
