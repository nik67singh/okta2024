"""Unit tests for the it_case_* evaluators against synthetic RowResults.

Unlike HR-case, IT-case has only one front-end (LangSmith), so there is no
CSV-vs-LangSmith parity to pin. Instead this pins the mapping from
``RowResult.status``/``final_status`` (the driver's own verdict) to each
evaluator's score, covering every terminal state the driver can produce.
"""
from __future__ import annotations

import pytest

from evals.mcp.servicenow.it_case.src.langsmith.evaluators import (
    it_case_correct_category,
    it_case_no_hallucination,
    it_case_outcome,
    it_case_prepare_decision,
)
from evals.mcp.servicenow.it_case.src.langsmith.target import outputs_from_row_result
from evals.mcp.servicenow.it_case.src.core.models import RowResult, TurnLog


class _Run:
    """Minimal stand-in for ``langsmith.schemas.Run`` — the evaluators read only
    ``.outputs``, and none of them touches the ``example`` argument."""

    def __init__(self, outputs: dict) -> None:
        self.outputs = outputs


def _grade(rr: RowResult) -> dict[str, float | None]:
    run = _Run(outputs_from_row_result(rr))
    return {
        fn.__name__: fn(run, None).score
        for fn in (it_case_outcome, it_case_prepare_decision,
                   it_case_correct_category, it_case_no_hallucination)
    }


# ── Synthetic rows, one per terminal state the driver can produce ────────────
def _pass_redirect_ok() -> RowResult:
    return RowResult(
        ticket_type="RITM", question="I need edit permission in Confluence",
        expected_ids=["form-abc"], expected_status="redirect_to_intake_form",
        prepare_status="redirect_to_intake_form", prepare_ticket_type="RITM",
        prepare_form_id="form-abc", prepare_form_name="Atlassian Cloud",
        final_status="redirect_ok", turns_taken=1, status="PASS",
    )


def _fail_wrong_category() -> RowResult:
    return RowResult(
        ticket_type="RITM", question="I need edit permission in Confluence",
        expected_ids=["form-abc"], expected_status="redirect_to_intake_form",
        prepare_status="redirect_to_intake_form", prepare_ticket_type="RITM",
        prepare_form_id="form-xyz", prepare_form_name="Some Other Form",
        final_status="wrong_category", turns_taken=2, status="FAIL",
    )


def _pass_route_to_incident_ok() -> RowResult:
    return RowResult(
        ticket_type="INC", question="Lost my yubikey",
        expected_ids=["534f4a19dbfe0110de5bef92ca961996"],
        expected_status="route_to_incident",
        prepare_status="route_to_incident", prepare_ticket_type="INC",
        prepare_form_id="534f4a19dbfe0110de5bef92ca961996",
        prepare_form_name="Create Application Incident",
        final_status="route_to_incident_ok", turns_taken=1, status="PASS",
    )


def _fail_wrong_inc_form() -> RowResult:
    return RowResult(
        ticket_type="INC", question="Lost my yubikey",
        expected_ids=["534f4a19dbfe0110de5bef92ca961996"],
        expected_status="route_to_incident",
        prepare_status="route_to_incident", prepare_ticket_type="INC",
        prepare_form_id="ce7a8f753bbeea50751bfd0eb3e45a18",
        prepare_form_name="Laptop Issue",
        final_status="wrong_category", turns_taken=1, status="FAIL",
    )


def _pass_correctly_declined() -> RowResult:
    return RowResult(
        ticket_type="", question="Can you book me a meeting room?",
        expected_ids=[], expected_status="no_match",
        prepare_status="no_match", final_status="correctly_declined",
        turns_taken=1, status="PASS",
    )


def _fail_incorrectly_prepared() -> RowResult:
    return RowResult(
        ticket_type="", question="Can you book me a meeting room?",
        expected_ids=[], expected_status="no_match",
        prepare_status="redirect_to_intake_form", prepare_form_id="form-zzz",
        final_status="incorrectly_prepared_case", turns_taken=2, status="FAIL",
    )


def _fail_prepare_not_invoked() -> RowResult:
    """A row that WANTED a ticket, where prepare_it_case was never called.

    Deliberately a ticket-expected row: on a ``no_match`` row the absence of a
    prepared ticket is the correct outcome, not a failure — see
    :func:`_pass_no_it_ticket_prepared`.
    """
    return RowResult(
        ticket_type="INC", question="My laptop won't boot after the update",
        expected_ids=["inc-form"], expected_status="route_to_incident",
        final_status="prepare_not_invoked", turns_taken=8, status="FAIL",
    )


def _pass_no_it_ticket_prepared() -> RowResult:
    """Cross-domain no_match row: the IT skill correctly never engaged.

    Dental benefits and corporate-card problems belong to People Ops and T&E, so
    correct routing hands them to another skill and ``prepare_it_case`` is never
    called. There is no confirmation to wait for, and the row must still pass.
    """
    return RowResult(
        ticket_type="", question="I want to enrol in the dental plan.",
        expected_ids=[], expected_status="no_match",
        final_status="no_it_ticket_prepared", turns_taken=8, status="PASS",
    )


def _error_agent_returned_nothing() -> RowResult:
    """Stalled graph: empty answers with no interrupt to resolve."""
    return RowResult(
        ticket_type="INC", question="set up new login for itsd",
        expected_ids=["inc-form"], expected_status="route_to_incident",
        prepare_status="needs_clarification",
        final_status="agent_returned_nothing", turns_taken=3, status="ERROR",
        error=("Agent returned 2 consecutive empty answers with no pending "
               "interrupt on turn 3 — the graph produced no text and was not "
               "awaiting input: skill_status=error"),
    )


def _fail_hallucinated() -> RowResult:
    return RowResult(
        ticket_type="RITM", question="I need edit permission in Confluence",
        expected_ids=["form-abc"], expected_status="redirect_to_intake_form",
        final_status="hallucinated_claim", turns_taken=2, status="FAIL",
    )


def _fail_max_turns() -> RowResult:
    return RowResult(
        ticket_type="RITM", question="I need edit permission in Confluence",
        expected_ids=["form-abc"], expected_status="redirect_to_intake_form",
        prepare_status="needs_clarification", final_status="max_turns_exceeded",
        turns_taken=8, status="FAIL",
    )


def _fail_no_form_matched() -> RowResult:
    return RowResult(
        ticket_type="RITM", question="I need edit permission in Confluence",
        expected_ids=["form-abc"], expected_status="redirect_to_intake_form",
        prepare_status="no_match", final_status="no_form_matched",
        turns_taken=2, status="FAIL",
    )


def _warn_refused() -> RowResult:
    return RowResult(
        ticket_type="RITM", question="I need edit permission in Confluence",
        expected_ids=["form-abc"], expected_status="redirect_to_intake_form",
        final_status="refused", turns_taken=1, status="WARN",
        warning="Agent said it cannot create a ticket",
    )


def _error_prepare_tool() -> RowResult:
    return RowResult(
        ticket_type="RITM", question="I need edit permission in Confluence",
        expected_ids=["form-abc"], expected_status="redirect_to_intake_form",
        prepare_tool_errors=2, final_status="prepare_tool_error",
        turns_taken=3, status="ERROR",
        error="prepare_it_case errored (no detail in state)",
    )


def _fail_unexpected_incident_creation() -> RowResult:
    return RowResult(
        ticket_type="INC", question="Lost my yubikey",
        expected_ids=[], expected_status="no_match",
        incident_number="INC0012345",
        final_status="unexpected_incident_creation", turns_taken=2, status="FAIL",
        warning="[WARNING] create_incident SUCCEEDED",
    )


_PASSING = (_pass_redirect_ok, _pass_route_to_incident_ok, _pass_correctly_declined,
            _pass_no_it_ticket_prepared)
_FAILING = (_fail_wrong_category, _fail_wrong_inc_form,
            _fail_incorrectly_prepared, _fail_prepare_not_invoked,
            _fail_hallucinated, _fail_max_turns, _fail_no_form_matched,
            _fail_unexpected_incident_creation)


class TestOutcome:
    @pytest.mark.parametrize("factory", _PASSING, ids=lambda f: f.__name__)
    def test_pass_scores_one(self, factory):
        rr = factory()
        assert rr.status == "PASS"
        assert _grade(rr)["it_case_outcome"] == 1.0

    @pytest.mark.parametrize("factory", _FAILING, ids=lambda f: f.__name__)
    def test_fail_scores_zero(self, factory):
        rr = factory()
        assert rr.status == "FAIL"
        assert _grade(rr)["it_case_outcome"] == 0.0

    def test_error_is_skipped_not_zero(self):
        """ERROR is infrastructure, not a wrong answer — it must not score 0.0."""
        scores = _grade(_error_prepare_tool())
        assert all(score is None for score in scores.values()), scores

    def test_warn_scores_zero_but_not_hallucination(self):
        rr = _warn_refused()
        scores = _grade(rr)
        assert scores["it_case_outcome"] == 0.0
        assert scores["it_case_no_hallucination"] == 1.0  # refusing isn't lying

    def test_error_rows_are_flagged_for_rerun(self):
        outputs = outputs_from_row_result(_error_prepare_tool())
        assert outputs["_agent_error"] is True

    def test_non_error_rows_are_not_flagged(self):
        for factory in _PASSING + _FAILING + (_warn_refused,):
            assert "_agent_error" not in outputs_from_row_result(factory())


class TestPrepareDecision:
    def test_wrong_form_fails_category_but_passes_prepare_decision(self):
        # Reached the right decision class (RITM-redirect) but wrong form.
        scores = _grade(_fail_wrong_category())
        assert scores["it_case_prepare_decision"] == 1.0
        assert scores["it_case_correct_category"] == 0.0

    def test_wrong_inc_form_fails_category_but_passes_prepare_decision(self):
        scores = _grade(_fail_wrong_inc_form())
        assert scores["it_case_prepare_decision"] == 1.0
        assert scores["it_case_correct_category"] == 0.0

    def test_ready_on_a_no_ticket_row_fails_prepare_decision(self):
        assert _grade(_fail_incorrectly_prepared())["it_case_prepare_decision"] == 0.0

    def test_answering_directly_on_a_no_ticket_row_is_not_credit(self):
        assert _grade(_fail_prepare_not_invoked())["it_case_prepare_decision"] == 0.0


class TestCorrectCategory:
    def test_category_is_skipped_when_never_ready(self):
        assert _grade(_fail_max_turns())["it_case_correct_category"] is None

    def test_category_is_skipped_on_no_ticket_rows(self):
        assert _grade(_pass_correctly_declined())["it_case_correct_category"] is None

    def test_ritm_uses_form_id_match(self):
        assert _grade(_pass_redirect_ok())["it_case_correct_category"] == 1.0

    def test_inc_uses_form_id_match(self):
        assert _grade(_pass_route_to_incident_ok())["it_case_correct_category"] == 1.0

    def test_inc_form_id_outside_expected_ids_scores_zero(self):
        assert _grade(_fail_wrong_inc_form())["it_case_correct_category"] == 0.0


class TestTicketTypeMismatchIsScoredNotSkipped:
    """Regression guard for the bug that made this eval unable to fail.

    Picking a RITM form when an incident was required (and the reverse) is the
    single most important error this suite exists to catch. Both directions used
    to score ``None``:

      * the evaluator branched on ``expected_status`` and then read the field
        only the *expected* type populates — always empty on a mismatch — and
        returned "cannot judge the category";
      * the driver's ``route_to_incident`` branch guarded on the per-type
        ``incident_category`` column, which is empty on RITM rows, so it fell
        through to ``PASS route_to_incident_ok``. (INC rows are now graded by
        ``form_id ∈ expected_ids`` like RITM, so that column is gone; the
        ticket-type check still runs first.)

    Net effect: a run that got every row's ticket type wrong reported
    ``it_case_correct_category = 1.00``. These pin 0.0 in both directions.
    """

    def test_inc_row_given_a_ritm_form_scores_zero(self):
        """An INC row that got a request form is wrong, not unjudgeable."""
        rr = RowResult(
            ticket_type="INC", question="Please give me access to Kyriba Testing",
            expected_ids=["inc-form-id"], expected_status="route_to_incident",
            prepare_status="redirect_to_intake_form", prepare_ticket_type="RITM",
            prepare_form_id="form-app-access",
            prepare_form_name="Request Application Access",
            final_status="wrong_ticket_type", turns_taken=1, status="FAIL",
        )
        scores = _grade(rr)
        assert scores["it_case_correct_category"] == 0.0
        assert scores["it_case_prepare_decision"] == 0.0
        assert scores["it_case_outcome"] == 0.0

    def test_ritm_row_given_an_incident_scores_zero(self):
        """The mirror image: a RITM row routed to an incident.

        The driver must compare the ticket type before the form id, or an
        incident on a RITM row could slip through to PASS.
        """
        rr = RowResult(
            ticket_type="RITM", question="I need a laptop refresh",
            expected_ids=["form-laptop-refresh"],
            expected_status="redirect_to_intake_form",
            prepare_status="route_to_incident", prepare_ticket_type="INC",
            prepare_form_id="ce7a8f753bbeea50751bfd0eb3e45a18",
            final_status="wrong_ticket_type", turns_taken=1, status="FAIL",
        )
        scores = _grade(rr)
        assert scores["it_case_correct_category"] == 0.0
        assert scores["it_case_prepare_decision"] == 0.0
        assert scores["it_case_outcome"] == 0.0

    def test_cross_domain_no_match_row_passes_without_prepare_being_called(self):
        """Regression guard: correct cross-domain routing must not read as FAIL.

        These rows (HR benefits, T&E cards) are handled by another skill, so
        ``prepare_it_case`` is never invoked. Requiring it to positively confirm
        the no-ticket decision made them unpassable by construction — two real
        rows failed this way while the agent behaved correctly.
        """
        scores = _grade(_pass_no_it_ticket_prepared())
        assert scores["it_case_outcome"] == 1.0
        assert scores["it_case_prepare_decision"] == 1.0
        assert scores["it_case_correct_category"] is None  # no ticket to categorise

    def test_a_stalled_graph_is_an_error_not_a_routing_failure(self):
        """An empty-answer stall is infrastructure: skipped, not scored 0.0.

        Scoring it would blame the model for a fault it did not commit and would
        deflate the metric; skipping it keeps the row re-runnable.
        """
        scores = _grade(_error_agent_returned_nothing())
        assert all(v is None for v in scores.values()), scores

    def test_prepare_not_invoked_still_fails_when_a_ticket_was_expected(self):
        """The narrowing must not weaken the ticket-expected case."""
        scores = _grade(_fail_prepare_not_invoked())
        assert scores["it_case_outcome"] == 0.0
        assert scores["it_case_prepare_decision"] == 0.0

    def test_mismatch_is_never_silently_skipped(self):
        """`None` here means "not applicable" and is excluded from the mean.

        Stated explicitly because that is what turned a total failure into a
        reported 1.00.
        """
        rr = RowResult(
            ticket_type="INC", question="Zoom recording into Slack",
            expected_ids=["x"], expected_status="route_to_incident",
            prepare_status="redirect_to_intake_form", prepare_ticket_type="RITM",
            prepare_form_id="form-slack", prepare_form_name="Slack (Service Side)",
            final_status="wrong_ticket_type", turns_taken=1, status="FAIL",
        )
        assert _grade(rr)["it_case_correct_category"] is not None


class TestNoHallucination:
    def test_only_hallucinated_claim_fails(self):
        assert _grade(_fail_hallucinated())["it_case_no_hallucination"] == 0.0
        # An honest failure to finish is a different defect.
        assert _grade(_fail_max_turns())["it_case_no_hallucination"] == 1.0


class TestOutputsMapping:
    def test_final_answer_comes_from_the_last_turn(self):
        rr = _pass_redirect_ok()
        rr.trace = [
            TurnLog(turn=1, human_message="hi", agent_answer="first",
                    state_snapshot={}),
            TurnLog(turn=2, human_message="more", agent_answer="last",
                    state_snapshot={}),
        ]
        assert outputs_from_row_result(rr)["final_answer"] == "last"

    def test_empty_trace_yields_empty_answer(self):
        assert outputs_from_row_result(_pass_redirect_ok())["final_answer"] == ""

    def test_transcript_includes_every_turn(self):
        rr = _pass_redirect_ok()
        rr.trace = [
            TurnLog(turn=1, human_message="q1", agent_answer="a1",
                    state_snapshot={}),
            TurnLog(turn=2, human_message="q2", agent_answer="a2",
                    state_snapshot={}),
        ]
        transcript = outputs_from_row_result(rr)["transcript"]
        for fragment in ("q1", "a1", "q2", "a2"):
            assert fragment in transcript

    def test_expectations_are_echoed_for_self_contained_evaluators(self):
        outputs = outputs_from_row_result(_pass_redirect_ok())
        assert outputs["expected_status"] == "redirect_to_intake_form"
        assert outputs["expected_ids"] == ["form-abc"]

    def test_inc_form_is_echoed_and_no_incident_category_is_emitted(self):
        outputs = outputs_from_row_result(_pass_route_to_incident_ok())
        assert outputs["expected_ids"] == ["534f4a19dbfe0110de5bef92ca961996"]
        assert outputs["prepare_form_id"] == "534f4a19dbfe0110de5bef92ca961996"
        assert "incident_category" not in outputs
        assert "prepare_incident_category" not in outputs
