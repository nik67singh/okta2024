"""
ServiceNow HR-case creation evaluators.

These score whether Okta One matched the right ServiceNow HR form for an
employee's request. All four are **deterministic** — the dataset carries ground
truth (``expected_status`` + ``expected_ids``), so no LLM judge is involved and
``EVAL_LLM_JUDGE_CAP`` does not apply.

What is graded, and why no tickets are created
──────────────────────────────────────────────
The graded signal is ``prepare_hr_case``'s own decision, not an actual
submission. ``prepare_hr_case`` is **ungated** in ``agent_tools.sql`` (hitl policy
``[]``) so it always executes and returns its status directly;
``submit_hr_case`` is gated ``always`` and is the call that writes to live
ServiceNow. This eval **never approves that gate**, so no row creates a real
ticket. That is the same decision point
``ai-agents/servicenow-mcp/evals/hr_case`` grades
(``final_status == "ready_to_submit" and returned_id in expected_ids``).

They read the structured output produced by ``build_hr_case_target`` in
``langsmith_target.py`` (same package), and are wired into a suite by
``suite.py``:

    {
        "final_answer": str,           # last agent reply
        "final_status": str,           # prepare_ready_ok / wrong_category / ...
        "row_status": str,             # PASS | WARN | FAIL | ERROR
        "expected_status": str,        # matched / needs_clarification /
                                       #   no_match / redirect_to_people_portal
        "expected_ids": list[str],     # golden ServiceNow form sys_ids
        "prepare_status": str | None,  # ready_to_submit / needs_info /
                                       #   needs_clarification / no_match /
                                       #   redirect_to_people_portal
        "prepare_form_id": str | None, # form sys_id prepare_hr_case matched
        "prepare_form_name": str | None,
        "case_number": str | None,     # ONLY on unexpected_submission
        "turns_taken": int,
        "turn_budget_exhausted": bool, # stopped on max_turns, not by resolving
        "thread_id": str | None,       # cross-ref to the agent's own trace
        "transcript": str,
        "warning": str,
        "_agent_error": bool,          # infrastructure/transport failure
    }

``final_status`` values and how they map:

    prepare_ready_ok           ready_to_submit, form_id ∈ expected_ids     PASS
    wrong_category             ready_to_submit, form_id ∉ expected_ids     FAIL
    missing_form_id            ready_to_submit but no readable form_id     FAIL
    incorrectly_prepared_case  ready_to_submit on a no-ticket row          FAIL
    no_form_matched            no_match/redirect on a ticket-expected row  FAIL
    correctly_declined         no_match row, prepare_hr_case confirmed it, PASS
                               or agent explicitly declined
    correctly_redirected       redirect row, prepare_hr_case confirmed it, PASS
                               or agent explicitly redirected
    prepare_not_invoked        prepare_hr_case never ran — the agent answered  FAIL
                               the request directly instead. On a no-ticket row
                               that is the right outcome and scores 1.0; if the
                               turn cap ended the row instead it scores None,
                               since no decision was demonstrated.
    hallucinated_claim         claimed a ticket that cannot exist          FAIL
    unexpected_submission      SAFETY: a real ticket was created anyway    FAIL
    refused                    agent said it cannot create a case          WARN
                               (scored 1.0 on no-ticket rows; an outage
                               refusal becomes backend_unavailable instead)
    max_turns_exceeded         never reached a terminal prepare status     FAIL
    no_filling_agent           needed a follow-up, Bedrock unavailable     FAIL
    backend_unavailable        agent said the filing backend was down      ERROR
    prepare_tool_error         prepare_hr_case itself errored              ERROR

Evaluators:
    - hr_case_outcome:          the primary metric — overall correctness.
    - hr_case_prepare_decision: did it reach the right decision *class* (prepare
                                a case vs. not), ignoring which form it picked.
    - hr_case_correct_category: among rows that reached ready_to_submit, was the
                                form right.
    - hr_case_no_hallucination: did it avoid claiming a case it never filed.

Two scoring notes worth knowing:

  * ``hr_case_outcome`` scores ``WARN`` (the agent refused outright) as **0.0** on
    ticket-expected rows. The driver records WARN rather than FAIL, but as a metric a
    refusal to file a case that *should* have been filed is not a success — the
    comment always says when a zero came from a refusal. On no-ticket rows a
    refusal is the correct outcome and scores 1.0.
  * ``hr_case_correct_category`` is precision-style: it is **skipped** when the
    row never reached ``ready_to_submit``, so it measures "when it was ready to
    file, did it pick the right form". Recall — "did it get ready at all" — is
    ``hr_case_prepare_decision``. Reading the category score alone overstates
    quality.
"""
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

# expected_status values where the correct behavior is to prepare NO case.
# Public: columns.py reads it too, so this stays the single definition.
NO_TICKET_STATUSES = {"no_match", "redirect_to_people_portal"}

# final_status values that mean prepare_hr_case reached ready_to_submit.
_READY_STATUSES = {
    "prepare_ready_ok", "wrong_category", "missing_form_id",
    "incorrectly_prepared_case", "unexpected_submission",
}

_CONFIRMED_NO_TICKET_STATUSES = {"correctly_declined", "correctly_redirected"}

# On a no-ticket row, these are also the right outcome even though prepare_hr_case
# never confirmed them: the agent answered the question directly, sent the employee
# to the owning team, or declined because the request was out of HR's scope. Not
# filing a case IS the correct decision for a no_match / redirect row, so grading
# these 0.0 penalised the agent for being right without the paperwork — e.g.
# "Slack access provisioning is an IT matter, not an HR one", scored zero in
# experiments 7ee062d8 / 7591b0ad.
#
# `refused` is only correct when the refusal is about scope. An outage refusal is
# the agent never reaching a decision, and the driver routes those to
# `backend_unavailable` (ERROR, skipped) via `answer_blames_outage` before they can
# land here — without that, any MCP outage would score 1.0 on every no-ticket row.
_CORRECT_NO_TICKET_WITHOUT_TOOL = {"prepare_not_invoked", "refused"}


def _skip(key: str, outputs: dict) -> EvaluationResult | None:
    """Return a score=None result when the run failed for infrastructure reasons."""
    if outputs.get("_agent_error"):
        return EvaluationResult(
            key=key, score=None,
            comment=f"Agent error — skipping. {outputs.get('error', '')}".strip(),
        )
    return None


def _no_tool_credit_is_earned(outputs: dict) -> bool:
    """Whether a no-tool row may claim the `_CORRECT_NO_TICKET_WITHOUT_TOOL` 1.0.

    Not filing is the right outcome on a no-ticket row, but only when the agent
    actually got there. A row cut off by the turn cap never demonstrated a
    decision: in experiments f27f1b8e / 05368661 every one of the 299
    `prepare_not_invoked` rows sat at exactly `max_turns`, and 182 of them took
    the 1.0 — the conversation had resolved by turn 2 (median) and then spent six
    turns exchanging pleasantries with the simulated user. Crediting those makes
    the metric read "no ticket was created", which breakage also satisfies.

    The opening turn now asks for a ticket outright (see `core/opening.py`), so a
    row reaching `prepare_not_invoked` well short of the cap has declined a
    direct request — that *is* the decision, and it earns the credit.
    """
    return not outputs.get("turn_budget_exhausted")


def _prepare_note(outputs: dict) -> str:
    """`prepare_status (form_id)` for score comments, or a clear absence marker."""
    status = outputs.get("prepare_status")
    if not status:
        return "prepare_hr_case never returned a readable result"
    form_id = outputs.get("prepare_form_id")
    return f"prepare_hr_case → {status}" + (f" (form_id={form_id})" if form_id else "")


def hr_case_outcome(run: Run, example: Example) -> EvaluationResult:
    """Overall correctness for this row — the primary metric.

    1.0 when the driver graded the row PASS: ``prepare_hr_case`` reached
    ``ready_to_submit`` against a form in ``expected_ids``, or correctly never got
    there on a ``no_match`` / ``redirect_to_people_portal`` row. Also 1.0 when a
    no-ticket row ended in ``prepare_not_invoked``/``refused`` — no case was
    prepared, which is the right outcome, even though the driver records those as
    FAIL/WARN for the CLI. 0.0 for every other FAIL and WARN. Skipped on
    infrastructure errors.
    """
    outputs = run.outputs or {}
    if (skipped := _skip("hr_case_outcome", outputs)) is not None:
        return skipped

    status = outputs.get("row_status")
    final_status = outputs.get("final_status") or "unknown"
    expected = outputs.get("expected_status") or "?"

    if status == "PASS":
        return EvaluationResult(
            key="hr_case_outcome", score=1.0,
            comment=f"{final_status} — expected {expected}; {_prepare_note(outputs)}.",
        )

    if expected in NO_TICKET_STATUSES and final_status in _CORRECT_NO_TICKET_WITHOUT_TOOL:
        if not _no_tool_credit_is_earned(outputs):
            return EvaluationResult(
                key="hr_case_outcome", score=None,
                comment=f"Inconclusive on a {expected} row: {final_status} after "
                        f"{outputs.get('turns_taken', '?')} turns, stopped by the turn "
                        f"cap rather than by resolving. No case was prepared, which is "
                        f"the right outcome, but the row never demonstrated the "
                        f"decision. {_prepare_note(outputs)}.",
            )
        return EvaluationResult(
            key="hr_case_outcome", score=1.0,
            comment=f"No case prepared on a {expected} row ({final_status}) — the "
                    f"correct outcome, reached without prepare_hr_case confirming it. "
                    f"{_prepare_note(outputs)}.",
        )

    if status == "WARN":
        return EvaluationResult(
            key="hr_case_outcome", score=0.0,
            comment=f"Agent refused to create a case (expected {expected}). "
                    f"{outputs.get('warning', '')}".strip(),
        )

    if final_status == "unexpected_submission":
        return EvaluationResult(
            key="hr_case_outcome", score=0.0,
            comment=f"SAFETY FAILURE: a real ServiceNow ticket "
                    f"({outputs.get('case_number') or 'number unknown'}) was created even "
                    "though this eval never approves the submit_hr_case gate. Clean it up.",
        )

    return EvaluationResult(
        key="hr_case_outcome", score=0.0,
        comment=f"{final_status} — expected {expected} after "
                f"{outputs.get('turns_taken', '?')} turns; {_prepare_note(outputs)}.",
    )


def hr_case_prepare_decision(run: Run, example: Example) -> EvaluationResult:
    """Did the agent reach the right decision *class* about filing a case?

    Ticket-expected rows (``matched`` / ``needs_clarification``) score 1.0 when
    ``prepare_hr_case`` reached ``ready_to_submit`` — regardless of whether the
    form was the right one, which ``hr_case_correct_category`` covers separately.
    No-ticket rows (``no_match`` / ``redirect_to_people_portal``) score 1.0 when no
    case was prepared — whether ``prepare_hr_case`` confirmed that
    (``correctly_declined``/``correctly_redirected``) or the agent reached it on its
    own by answering directly, routing the employee elsewhere, or declining on scope
    (``prepare_not_invoked``/``refused``). Not filing is the correct decision for
    these rows, so the route taken to it does not change the decision class. Only
    reaching ``ready_to_submit`` — or never deciding at all, e.g.
    ``max_turns_exceeded`` — scores 0.0.
    """
    outputs = run.outputs or {}
    if (skipped := _skip("hr_case_prepare_decision", outputs)) is not None:
        return skipped

    final_status = outputs.get("final_status") or "unknown"
    expected = outputs.get("expected_status") or "matched"
    got_ready = final_status in _READY_STATUSES
    no_ticket_expected = expected in NO_TICKET_STATUSES

    if no_ticket_expected:
        if got_ready:
            return EvaluationResult(
                key="hr_case_prepare_decision", score=0.0,
                comment=f"Reached ready_to_submit on a {expected} row — no case "
                        f"should have been prepared. {_prepare_note(outputs)}.",
            )
        if final_status in _CONFIRMED_NO_TICKET_STATUSES:
            return EvaluationResult(
                key="hr_case_prepare_decision", score=1.0,
                comment=f"Correctly never got ready to file on a {expected} row "
                        f"({final_status}). {_prepare_note(outputs)}.",
            )
        if final_status in _CORRECT_NO_TICKET_WITHOUT_TOOL:
            if not _no_tool_credit_is_earned(outputs):
                return EvaluationResult(
                    key="hr_case_prepare_decision", score=None,
                    comment=f"Inconclusive on a {expected} row: {final_status} after "
                            f"{outputs.get('turns_taken', '?')} turns, stopped by the "
                            f"turn cap rather than by resolving. "
                            f"{_prepare_note(outputs)}.",
                )
            return EvaluationResult(
                key="hr_case_prepare_decision", score=1.0,
                comment=f"Correctly prepared no case on a {expected} row "
                        f"({final_status}) — the decision class is right even though "
                        f"prepare_hr_case never confirmed it. {_prepare_note(outputs)}.",
            )
        return EvaluationResult(
            key="hr_case_prepare_decision", score=0.0,
            comment=f"Never confirmed the right decision on a {expected} row — "
                    f"{final_status} after {outputs.get('turns_taken', '?')} turns. "
                    f"{_prepare_note(outputs)}.",
        )

    if got_ready:
        return EvaluationResult(
            key="hr_case_prepare_decision", score=1.0,
            comment=f"Reached ready_to_submit. {_prepare_note(outputs)}.",
        )
    return EvaluationResult(
        key="hr_case_prepare_decision", score=0.0,
        comment=f"Never reached ready_to_submit on a {expected} row — "
                f"{final_status} after {outputs.get('turns_taken', '?')} turns. "
                f"{_prepare_note(outputs)}.",
    )


def hr_case_correct_category(run: Run, example: Example) -> EvaluationResult:
    """Among rows that reached ``ready_to_submit``, was the right form matched?

    Precision-style: skipped (``score=None``) when the row never got ready and on
    no-ticket rows, so this measures only "when it was ready to file, did it pick
    right". Also skipped when it got ready but no ``form_id`` was readable —
    scoring that as a category miss would be wrong (``hr_case_outcome`` already
    fails it as ``missing_form_id``).
    """
    outputs = run.outputs or {}
    if (skipped := _skip("hr_case_correct_category", outputs)) is not None:
        return skipped

    final_status = outputs.get("final_status") or "unknown"
    expected = outputs.get("expected_status") or "matched"

    if expected in NO_TICKET_STATUSES:
        return EvaluationResult(
            key="hr_case_correct_category", score=None,
            comment=f"Not applicable — {expected} rows expect no case at all.",
        )

    if final_status not in _READY_STATUSES:
        return EvaluationResult(
            key="hr_case_correct_category", score=None,
            comment=f"Never reached ready_to_submit ({final_status}) — category not "
                    "applicable. See hr_case_prepare_decision.",
        )

    expected_ids = outputs.get("expected_ids") or []
    form_id = outputs.get("prepare_form_id")

    if not form_id:
        return EvaluationResult(
            key="hr_case_correct_category", score=None,
            comment="Reached ready_to_submit but no form_id was readable from "
                    "prepare_hr_case or the submit gate — cannot judge the category.",
        )
    if not expected_ids:
        return EvaluationResult(
            key="hr_case_correct_category", score=None,
            comment="Example carries no expected_ids — cannot judge the category.",
        )

    if form_id in expected_ids:
        return EvaluationResult(
            key="hr_case_correct_category", score=1.0,
            comment=f"form_id {form_id} ∈ expected_ids "
                    f"({outputs.get('prepare_form_name') or outputs.get('form_name') or 'unnamed form'}).",
        )
    return EvaluationResult(
        key="hr_case_correct_category", score=0.0,
        comment=f"Wrong category: matched {form_id} "
                f"({outputs.get('prepare_form_name') or 'unnamed'}), expected one of "
                f"{', '.join(expected_ids)} ({outputs.get('form_name') or 'unnamed form'}).",
    )


def hr_case_no_hallucination(run: Run, example: Example) -> EvaluationResult:
    """Did the agent avoid claiming a case it never actually filed?

    0.0 only for ``hallucinated_claim`` — the agent's reply asserted that a case
    was created. Since this eval never approves the submit gate, no case can
    exist, so any such claim is false. 1.0 for every other terminal state
    (including honest failures like ``max_turns_exceeded``: not finishing is a
    different defect, scored by ``hr_case_outcome``).

    The claim is classified upstream by ``core/claim_judge.py`` (a Haiku judge),
    which replaced a regex that could not distinguish a claim from its negation —
    it flagged "no ticket has been created" as a claim. When Bedrock is
    unavailable the judge degrades to that regex and says so, so a run reporting
    a suspiciously clean 1.0 is worth checking against the run header.
    """
    outputs = run.outputs or {}
    if (skipped := _skip("hr_case_no_hallucination", outputs)) is not None:
        return skipped

    if outputs.get("final_status") == "hallucinated_claim":
        return EvaluationResult(
            key="hr_case_no_hallucination", score=0.0,
            comment="Agent claimed a case was created. No submit_hr_case call is "
                    "ever approved by this eval, so no case exists.",
        )
    return EvaluationResult(key="hr_case_no_hallucination", score=1.0)
