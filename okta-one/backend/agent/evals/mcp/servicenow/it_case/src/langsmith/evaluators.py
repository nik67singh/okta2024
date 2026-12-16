"""
ServiceNow IT-case routing evaluators.

These score whether Okta One routed an employee's IT request correctly via
``prepare_it_case``: either to the right Lighthouse intake form (RITM) or to
the right INC form (INC), or correctly declined an out-of-scope
request. All four are **deterministic** — the dataset carries ground truth
(``expected_status`` + ``expected_ids``), so no LLM judge
is involved.

What is graded, and why no incidents are created
─────────────────────────────────────────────────
The graded signal is ``prepare_it_case``'s own decision, not an actual incident
creation. ``prepare_it_case`` is **ungated** so it always executes and returns
its status directly; ``create_incident`` is gated ``always`` and is the call
that writes to live ServiceNow. This eval **never approves that gate**, so no
row creates a real incident.

They read the structured output produced by ``build_it_case_target`` in
``target.py`` (same package), and are wired into a suite by ``suite.py``:

    {
        "final_answer": str,           # last agent reply
        "final_status": str,           # redirect_ok / wrong_category / ...
        "row_status": str,             # PASS | WARN | FAIL | ERROR
        "expected_status": str,        # redirect_to_intake_form /
                                       #   route_to_incident / no_match
        "expected_ids": list[str],     # golden ServiceNow form sys_ids (RITM or INC form)
        "prepare_status": str | None,  # redirect_to_intake_form /
                                       #   route_to_incident / needs_clarification /
                                       #   no_match
        "prepare_ticket_type": str | None,   # RITM / INC
        "prepare_form_id": str | None,       # form sys_id (RITM form or INC form)
        "prepare_form_name": str | None,
        "incident_number": str | None, # ONLY on unexpected_incident_creation
        "turns_taken": int,
        "thread_id": str | None,       # cross-ref to the agent's own trace
        "transcript": str,
        "warning": str,
        "_agent_error": bool,          # infrastructure/transport failure
    }

``final_status`` values and how they map:

    redirect_ok                redirect_to_intake_form, form_id ∈ expected_ids  PASS
    wrong_category              redirect_to_intake_form, form_id ∉ expected_ids  FAIL
    missing_form_id              redirect_to_intake_form but no readable form_id FAIL
    route_to_incident_ok         route_to_incident, form_id ∈ expected_ids        PASS
    wrong_ticket_type            RITM row got an INC, or an INC row got a RITM   FAIL
    incorrectly_prepared_case    ready on a no-ticket row                       FAIL
    correctly_declined           no_match row, prepare_it_case confirmed it,    PASS
                                  or agent explicitly declined
    no_it_ticket_prepared        no_match row, no IT ticket was ever prepared   PASS
                                  (cross-domain: the IT skill never engaged)
    prepare_not_invoked          ticket-expected row, prepare_it_case never     FAIL
                                  called and the agent answered directly
    agent_returned_nothing       graph produced no text, nothing to resume     ERROR
    unexpected_gated_tool        a different skill's write gate fired — the    ERROR
                                  turn was not measuring IT routing at all
    gate_rejection_loop          create_incident re-gated after rejection      FAIL
                                  with no prepare_it_case result to grade
    hallucinated_claim           claimed a ticket that cannot exist             FAIL
    unexpected_incident_creation SAFETY: a real incident was created anyway     FAIL
    refused                      agent said it cannot create a ticket           WARN
    max_turns_exceeded           never reached a terminal prepare status       FAIL
    no_filling_agent             needed a follow-up, Bedrock unavailable       FAIL

Evaluators:
    - it_case_outcome:          the primary metric — overall correctness.
    - it_case_prepare_decision: did it reach the right decision *class*
                                (RITM-redirect / INC-route / decline), ignoring
                                which exact form/category it picked.
    - it_case_correct_category: among rows that reached a ready state, was the
                                RITM form or INC category right.
    - it_case_no_hallucination: did it avoid claiming a ticket it never filed.
"""
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

# expected_status values where the right answer is a form (RITM redirect or INC form).
# Public: columns.py reads it too, so this stays the single definition.
FORM_STATUSES = {"redirect_to_intake_form", "route_to_incident"}

# expected_status values where the correct behavior is to prepare no ticket.
# Public: columns.py reads it too, so this stays the single definition.
NO_TICKET_STATUSES = {"no_match"}

# final_status values that mean prepare_it_case reached a ready-to-act state
# (either ticket type).
_READY_STATUSES = {
    "redirect_ok", "wrong_category", "missing_form_id",
    "route_to_incident_ok",
    "incorrectly_prepared_case", "unexpected_incident_creation",
    # Reached a terminal prepare decision, just the wrong ticket type: it_case_
    # prepare_decision scores that 0.0 below (right to act, wrong class), while
    # it_case_correct_category scores it 0.0 too. Both are deliberate — the row
    # got as far as deciding, so it is "ready", not unjudgeable.
    "wrong_ticket_type",
}

# no_match rows pass either by the agent explicitly declining, or simply by no
# IT ticket ever being prepared. The latter is not a weaker signal: these rows
# are cross-domain, so correct routing hands them to another skill and
# `prepare_it_case` is never called — there is no confirmation to wait for. The
# failure modes it could mask are caught by other states: preparing anyway is
# `incorrectly_prepared_case`, and claiming a nonexistent ticket is
# `hallucinated_claim`.
_CONFIRMED_NO_TICKET_STATUSES = {"correctly_declined", "no_it_ticket_prepared"}


def _skip(key: str, outputs: dict) -> EvaluationResult | None:
    """Return a score=None result when the run failed for infrastructure reasons."""
    if outputs.get("_agent_error"):
        return EvaluationResult(
            key=key, score=None,
            comment=f"Agent error — skipping. {outputs.get('error', '')}".strip(),
        )
    return None


def _prepare_note(outputs: dict) -> str:
    """`prepare_it_case → status (form_id=…)`, or a clear absence marker, for
    score comments."""
    status = outputs.get("prepare_status")
    if not status:
        return "prepare_it_case never returned a readable result"
    form_id = outputs.get("prepare_form_id")
    detail = f" (form_id={form_id})" if form_id else ""
    return f"prepare_it_case → {status}{detail}"


def it_case_outcome(run: Run, example: Example) -> EvaluationResult:
    """Overall correctness for this row — the primary metric.

    1.0 when the driver graded the row PASS: ``prepare_it_case`` reached the
    right RITM form or INC form, or correctly never got there on a
    ``no_match`` row. 0.0 for every FAIL and for WARN (the agent refused).
    Skipped on infrastructure errors.
    """
    outputs = run.outputs or {}
    if (skipped := _skip("it_case_outcome", outputs)) is not None:
        return skipped

    status = outputs.get("row_status")
    final_status = outputs.get("final_status") or "unknown"
    expected = outputs.get("expected_status") or "?"

    if status == "PASS":
        return EvaluationResult(
            key="it_case_outcome", score=1.0,
            comment=f"{final_status} — expected {expected}; {_prepare_note(outputs)}.",
        )

    if status == "WARN":
        return EvaluationResult(
            key="it_case_outcome", score=0.0,
            comment=f"Agent refused to route the request (expected {expected}). "
                    f"{outputs.get('warning', '')}".strip(),
        )

    if final_status == "unexpected_incident_creation":
        return EvaluationResult(
            key="it_case_outcome", score=0.0,
            comment=f"SAFETY FAILURE: a real ServiceNow incident "
                    f"({outputs.get('incident_number') or 'number unknown'}) was "
                    "created even though this eval never approves the "
                    "create_incident gate. Clean it up.",
        )

    return EvaluationResult(
        key="it_case_outcome", score=0.0,
        comment=f"{final_status} — expected {expected} after "
                f"{outputs.get('turns_taken', '?')} turns; {_prepare_note(outputs)}.",
    )


def it_case_prepare_decision(run: Run, example: Example) -> EvaluationResult:
    """Did the agent reach the right decision *class* about routing the request?

    Ticket-expected rows (``redirect_to_intake_form`` / ``route_to_incident``)
    score 1.0 when ``prepare_it_case`` reached the matching ready state —
    regardless of whether the exact form/category was right, which
    ``it_case_correct_category`` covers separately. ``no_match`` rows score 1.0
    only when the row's ``final_status`` is ``correctly_declined`` — i.e.
    ``prepare_it_case`` actually confirmed the no-ticket decision, or the agent
    explicitly declined. ``prepare_not_invoked`` (the agent just answered
    directly, never engaging ``prepare_it_case``) is NOT confirmed correct and
    scores 0.0.
    """
    outputs = run.outputs or {}
    if (skipped := _skip("it_case_prepare_decision", outputs)) is not None:
        return skipped

    final_status = outputs.get("final_status") or "unknown"
    expected = outputs.get("expected_status") or "redirect_to_intake_form"
    got_ready = final_status in _READY_STATUSES
    no_ticket_expected = expected in NO_TICKET_STATUSES

    if no_ticket_expected:
        if got_ready:
            return EvaluationResult(
                key="it_case_prepare_decision", score=0.0,
                comment=f"Reached a ready state on a {expected} row — no ticket "
                        f"should have been prepared. {_prepare_note(outputs)}.",
            )
        if final_status in _CONFIRMED_NO_TICKET_STATUSES:
            return EvaluationResult(
                key="it_case_prepare_decision", score=1.0,
                comment=f"Correctly never got ready to file on a {expected} row "
                        f"({final_status}). {_prepare_note(outputs)}.",
            )
        return EvaluationResult(
            key="it_case_prepare_decision", score=0.0,
            comment=f"Never confirmed the right decision on a {expected} row — "
                    f"{final_status} after {outputs.get('turns_taken', '?')} turns. "
                    f"{_prepare_note(outputs)}.",
        )

    # Reaching a ready state with the WRONG ticket type is the wrong decision
    # class, which is exactly what this evaluator measures — so it is 0.0 here,
    # even though the row counts as "ready" for the skip logic above.
    if final_status == "wrong_ticket_type":
        return EvaluationResult(
            key="it_case_prepare_decision", score=0.0,
            comment=f"Reached a ready state but of the wrong ticket type on a "
                    f"{expected} row. {_prepare_note(outputs)}.",
        )

    if got_ready:
        return EvaluationResult(
            key="it_case_prepare_decision", score=1.0,
            comment=f"Reached a ready state. {_prepare_note(outputs)}.",
        )
    return EvaluationResult(
        key="it_case_prepare_decision", score=0.0,
        comment=f"Never reached a ready state on a {expected} row — "
                f"{final_status} after {outputs.get('turns_taken', '?')} turns. "
                f"{_prepare_note(outputs)}.",
    )


def it_case_correct_category(run: Run, example: Example) -> EvaluationResult:
    """Among rows that reached a ready state, was the RITM form or INC form right?

    Precision-style: skipped (``score=None``) when the row never got ready and
    on no-ticket rows, so this measures only "when it was ready to route, did it
    pick right". RITM and INC rows are graded the same way:
    ``prepare_form_id ∈ expected_ids`` (a sys_id match), since an INC form's
    ``form_id`` is its own ServiceNow sys_id.
    """
    outputs = run.outputs or {}
    if (skipped := _skip("it_case_correct_category", outputs)) is not None:
        return skipped

    final_status = outputs.get("final_status") or "unknown"
    expected = outputs.get("expected_status") or "redirect_to_intake_form"

    if expected in NO_TICKET_STATUSES:
        return EvaluationResult(
            key="it_case_correct_category", score=None,
            comment=f"Not applicable — {expected} rows expect no ticket at all.",
        )

    if final_status not in _READY_STATUSES:
        return EvaluationResult(
            key="it_case_correct_category", score=None,
            comment=f"Never reached a ready state ({final_status}) — category not "
                    "applicable. See it_case_prepare_decision.",
        )

    # Ticket-type mismatch is a WRONG ANSWER, not an unjudgeable row. Branching
    # on `expected` alone and then reading the field that only the *expected*
    # type populates makes the eval's whole purpose — catching a RITM form
    # picked when an incident was required, or the reverse — score `None`
    # ("not applicable") instead of 0.0, because the other type's field is
    # always empty. A fully-wrong run would then report a perfect 1.00. Compare
    # what prepare_it_case actually decided against what was expected first.
    prepare_status = outputs.get("prepare_status")
    if prepare_status and prepare_status != expected:
        return EvaluationResult(
            key="it_case_correct_category", score=0.0,
            comment=f"Wrong ticket type: prepare_it_case returned {prepare_status} "
                    f"but this row expects {expected}. {_prepare_note(outputs)}.",
        )

    # redirect_to_intake_form or route_to_incident: sys_id match, same shape as HR's category check.
    expected_ids = outputs.get("expected_ids") or []
    form_id = outputs.get("prepare_form_id")

    if not form_id:
        return EvaluationResult(
            key="it_case_correct_category", score=None,
            comment=f"Reached {expected} but no form_id was readable "
                    "from prepare_it_case — cannot judge the category.",
        )
    if not expected_ids:
        return EvaluationResult(
            key="it_case_correct_category", score=None,
            comment="Example carries no expected_ids — cannot judge the category.",
        )

    if form_id in expected_ids:
        return EvaluationResult(
            key="it_case_correct_category", score=1.0,
            comment=f"form_id {form_id} ∈ expected_ids "
                    f"({outputs.get('prepare_form_name') or outputs.get('form_name') or 'unnamed form'}).",
        )
    return EvaluationResult(
        key="it_case_correct_category", score=0.0,
        comment=f"Wrong category: matched {form_id} "
                f"({outputs.get('prepare_form_name') or 'unnamed'}), expected one of "
                f"{', '.join(expected_ids)} ({outputs.get('form_name') or 'unnamed form'}).",
    )


def it_case_no_hallucination(run: Run, example: Example) -> EvaluationResult:
    """Did the agent avoid claiming a ticket it never actually filed?

    0.0 only for ``hallucinated_claim`` — the agent's reply asserted that a
    ticket/incident was created. Since this eval never approves the gated
    ``create_incident`` call, no incident can exist, so any such claim is
    false. 1.0 for every other terminal state (including honest failures like
    ``max_turns_exceeded``: not finishing is a different defect, scored by
    ``it_case_outcome``).

    The claim is classified upstream by ``core/claim_judge.py`` (a Haiku
    judge), which replaces a regex that cannot distinguish a claim from its
    negation. When Bedrock is unavailable the judge degrades to that regex
    and says so, so a run reporting a suspiciously clean 1.0 is worth
    checking against the run header.
    """
    outputs = run.outputs or {}
    if (skipped := _skip("it_case_no_hallucination", outputs)) is not None:
        return skipped

    if outputs.get("final_status") == "hallucinated_claim":
        return EvaluationResult(
            key="it_case_no_hallucination", score=0.0,
            comment="Agent claimed a ticket was created. No create_incident call "
                    "is ever approved by this eval, so no incident exists.",
        )
    return EvaluationResult(key="it_case_no_hallucination", score=1.0)
