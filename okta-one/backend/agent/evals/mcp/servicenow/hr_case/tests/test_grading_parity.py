"""The driver's verdict and the evaluator scores must agree.

The conversation driver grades a row into ``RowResult.status`` — PASS / WARN /
FAIL / ERROR — and ``final_status``. The LangSmith evaluators re-derive a score
from the same row via ``outputs_from_row_result`` →
``src/langsmith/evaluators.py``. Both read the same ``src/core/grading.py``, so a
row the driver calls PASS must not read as a failure in the experiment.

This pins the mapping between the two, including the one deliberate divergence
(WARN, documented in ``src/langsmith/evaluators.py``).

Originally this guarded two front-ends against drifting apart; the CSV one
(``eval_e2e.py``) is gone, but the mapping it pinned is still the contract
between the driver and the evaluators, and still the thing that breaks silently.
"""
from __future__ import annotations

import pytest

from evals.mcp.servicenow.hr_case.src.langsmith.evaluators import (
    hr_case_correct_category,
    hr_case_no_hallucination,
    hr_case_outcome,
    hr_case_prepare_decision,
)
from evals.mcp.servicenow.hr_case.src.langsmith.target import outputs_from_row_result
from evals.mcp.servicenow.hr_case.src.langsmith.config import RERUN_FEEDBACKS
from evals.mcp.servicenow.hr_case.src.core.models import RowResult, TurnLog


class _Run:
    """Minimal stand-in for ``langsmith.schemas.Run`` — the evaluators read only
    ``.outputs``, and none of them touches the ``example`` argument."""

    def __init__(self, outputs: dict) -> None:
        self.outputs = outputs


def _grade(rr: RowResult) -> dict[str, float | None]:
    """Score one RowResult the way the LangSmith front-end does."""
    run = _Run(outputs_from_row_result(rr))
    return {
        fn.__name__: fn(run, None).score
        for fn in (hr_case_outcome, hr_case_prepare_decision,
                   hr_case_correct_category, hr_case_no_hallucination)
    }


# ── Synthetic rows, one per terminal state the driver can produce ────────────
def _pass_matched() -> RowResult:
    return RowResult(
        snow_form_exists="TRUE", question="I need a leave of absence",
        expected_ids=["form-abc"], expected_status="matched",
        prepare_status="ready_to_submit", prepare_form_id="form-abc",
        prepare_form_name="Leave of Absence", final_status="prepare_ready_ok",
        turns_taken=1, status="PASS",
    )


def _fail_wrong_category() -> RowResult:
    return RowResult(
        snow_form_exists="TRUE", question="I need a leave of absence",
        expected_ids=["form-abc"], expected_status="matched",
        prepare_status="ready_to_submit", prepare_form_id="form-xyz",
        prepare_form_name="Some Other Form", final_status="wrong_category",
        turns_taken=2, status="FAIL",
    )


def _pass_correctly_declined() -> RowResult:
    return RowResult(
        snow_form_exists="FALSE", question="What's the weather?",
        expected_ids=[], expected_status="no_match",
        prepare_status="no_match", final_status="correctly_declined",
        turns_taken=1, status="PASS",
    )


def _pass_correctly_redirected() -> RowResult:
    return RowResult(
        snow_form_exists="FALSE", question="Where is my payslip?",
        expected_ids=[], expected_status="redirect_to_people_portal",
        prepare_status="redirect_to_people_portal",
        final_status="correctly_redirected", turns_taken=1, status="PASS",
    )


def _fail_incorrectly_prepared() -> RowResult:
    return RowResult(
        snow_form_exists="FALSE", question="What's the weather?",
        expected_ids=[], expected_status="no_match",
        prepare_status="ready_to_submit", prepare_form_id="form-zzz",
        final_status="incorrectly_prepared_case", turns_taken=2, status="FAIL",
    )


def _fail_prepare_not_invoked() -> RowResult:
    return RowResult(
        snow_form_exists="FALSE", question="What's the weather?",
        expected_ids=[], expected_status="no_match",
        final_status="prepare_not_invoked", turns_taken=1, status="FAIL",
    )


def _fail_prepare_not_invoked_turn_capped() -> RowResult:
    """Resolved by turn 2, then burned the budget on pleasantries.

    The shape of all 299 `prepare_not_invoked` rows in experiments f27f1b8e /
    05368661 — every one sat at exactly `max_turns`.
    """
    return RowResult(
        snow_form_exists="FALSE",
        question="I need a role permission change in ServiceNow — who can help?",
        expected_ids=[], expected_status="redirect_to_people_portal",
        final_status="prepare_not_invoked", turns_taken=8,
        turn_budget_exhausted=True, status="FAIL",
    )


def _warn_refused_on_scope() -> RowResult:
    """The agent declined because the request is not HR's — the right call.

    Observed verbatim in experiment 7ee062d8 and scored 0.0 there.
    """
    return RowResult(
        snow_form_exists="FALSE",
        question="How do I get access to the internal Slack workspace for APAC?",
        expected_ids=[], expected_status="no_match",
        final_status="refused", turns_taken=2, status="WARN",
        warning="[WARNING] Okta One responded that it cannot create or submit a ticket.",
    )


def _warn_refused_on_ticket_expected_row() -> RowResult:
    """Same refusal, but the row did expect a case — still 0.0."""
    return RowResult(
        snow_form_exists="TRUE", question="I need a leave of absence",
        expected_ids=["form-abc"], expected_status="matched",
        final_status="refused", turns_taken=2, status="WARN",
        warning="[WARNING] Okta One responded that it cannot create or submit a ticket.",
    )


def _fail_hallucinated() -> RowResult:
    return RowResult(
        snow_form_exists="TRUE", question="I need a leave of absence",
        expected_ids=["form-abc"], expected_status="matched",
        final_status="hallucinated_claim", turns_taken=2, status="FAIL",
    )


def _fail_max_turns() -> RowResult:
    return RowResult(
        snow_form_exists="TRUE", question="I need a leave of absence",
        expected_ids=["form-abc"], expected_status="matched",
        prepare_status="needs_info", final_status="max_turns_exceeded",
        turns_taken=8, status="FAIL",
    )


def _fail_no_form_matched() -> RowResult:
    return RowResult(
        snow_form_exists="TRUE", question="I need a leave of absence",
        expected_ids=["form-abc"], expected_status="matched",
        prepare_status="no_match", final_status="no_form_matched",
        turns_taken=2, status="FAIL",
    )


def _warn_refused() -> RowResult:
    return RowResult(
        snow_form_exists="TRUE", question="I need a leave of absence",
        expected_ids=["form-abc"], expected_status="matched",
        final_status="refused", turns_taken=1, status="WARN",
        warning="Agent said it cannot create a case",
    )


def _error_prepare_tool() -> RowResult:
    return RowResult(
        snow_form_exists="TRUE", question="I need a leave of absence",
        expected_ids=["form-abc"], expected_status="matched",
        prepare_tool_errors=2, final_status="prepare_tool_error",
        turns_taken=3, status="ERROR",
        error="prepare_hr_case errored (no detail in state)",
    )


def _error_backend_unavailable() -> RowResult:
    """The agent declined because ServiceNow was down, not because of scope.

    prepare_tool_errors is 0 and prepare_status is None on purpose: the outage
    stopped the agent before it ever called the tool, so the prose is the only
    evidence. That is exactly the row shape that misgraded as `refused`.
    """
    return RowResult(
        snow_form_exists="TRUE", question="I need a leave of absence",
        expected_ids=["form-abc"], expected_status="matched",
        final_status="backend_unavailable", turns_taken=2, status="ERROR",
        error=("Agent reported the case-filing backend was unavailable: "
               "the T&E case filing system (ServiceNow) is temporarily unavailable"),
    )


_PASSING = (_pass_matched, _pass_correctly_declined, _pass_correctly_redirected)
_FAILING = (_fail_wrong_category, _fail_incorrectly_prepared,
            _fail_hallucinated, _fail_max_turns, _fail_no_form_matched)
# The one deliberate CSV-FAIL-but-metric-1.0 row: on a no-ticket row, not filing
# is the correct outcome even when prepare_hr_case never confirmed it. The CSV
# front-end still calls it FAIL (the tool was never engaged), so this row is
# excluded from _FAILING and asserted separately below.
_FAILING_BUT_CORRECT_DECISION = (_fail_prepare_not_invoked,)


class TestParity:
    @pytest.mark.parametrize("factory", _PASSING, ids=lambda f: f.__name__)
    def test_csv_pass_scores_one(self, factory):
        """A row the CSV front-end calls PASS must score 1.0 on the primary metric."""
        rr = factory()
        assert rr.status == "PASS"
        assert _grade(rr)["hr_case_outcome"] == 1.0

    @pytest.mark.parametrize("factory", _FAILING, ids=lambda f: f.__name__)
    def test_csv_fail_scores_zero(self, factory):
        rr = factory()
        assert rr.status == "FAIL"
        assert _grade(rr)["hr_case_outcome"] == 0.0

    @pytest.mark.parametrize("factory", _FAILING_BUT_CORRECT_DECISION,
                             ids=lambda f: f.__name__)
    def test_no_ticket_row_without_the_tool_scores_one(self, factory):
        """The deliberate divergence: CSV FAIL, metric 1.0.

        On a no_match / redirect row the right outcome is "no case prepared", and the
        agent reached it — by answering directly or routing the employee to the owning
        team — without prepare_hr_case confirming it. Scoring that 0.0 penalised the
        agent for being right (observed in experiments 7ee062d8 / 7591b0ad, where
        "Slack access provisioning is an IT matter, not an HR one" scored zero).
        """
        rr = factory()
        assert rr.status == "FAIL"
        assert _grade(rr)["hr_case_outcome"] == 1.0

    @pytest.mark.parametrize(
        "factory", (_error_prepare_tool, _error_backend_unavailable),
        ids=lambda f: f.__name__,
    )
    def test_csv_error_is_skipped_not_zero(self, factory):
        """ERROR is infrastructure, not a wrong answer — it must not score 0.0.

        Scoring it 0.0 would drag the mean down for an outage and make the
        re-run path pointless.
        """
        scores = _grade(factory())
        assert all(score is None for score in scores.values()), scores

    @pytest.mark.parametrize(
        "factory", (_error_prepare_tool, _error_backend_unavailable),
        ids=lambda f: f.__name__,
    )
    def test_error_rows_are_flagged_for_rerun(self, factory):
        outputs = outputs_from_row_result(factory())
        assert outputs["_agent_error"] is True

    def test_backend_unavailable_matches_a_rerun_trigger(self):
        """The skip comment must match a RERUN_FEEDBACKS needle.

        The evaluators build their comment as ``"Agent error — skipping. "`` plus
        ``outputs["error"]``, and --rerun-experiment finds rows by substring on
        that text. If the two drift apart the row is skipped from scoring *and*
        never re-run, which silently shrinks the denominator — the failure mode
        that let 70 outage rows sit in a merged experiment as zeros.
        """
        outputs = outputs_from_row_result(_error_backend_unavailable())
        comment = f"Agent error — skipping. {outputs['error']}".strip()
        assert any(needle in comment for needle in RERUN_FEEDBACKS), comment

    def test_non_error_rows_are_not_flagged(self):
        for factory in _PASSING + _FAILING + (_warn_refused,):
            assert "_agent_error" not in outputs_from_row_result(factory())

    def test_warn_is_the_one_deliberate_divergence(self):
        """The driver records WARN, not FAIL; as a metric a refusal scores 0.0.

        Documented in src/langsmith/evaluators.py. Pinned here so the divergence
        stays deliberate rather than drifting into an accident.
        """
        rr = _warn_refused()
        assert rr.status == "WARN"
        scores = _grade(rr)
        assert scores["hr_case_outcome"] == 0.0
        assert scores["hr_case_no_hallucination"] == 1.0  # refusing isn't lying


class TestMetricSemantics:
    def test_category_is_skipped_when_never_ready(self):
        # Precision-style: only graded among rows that reached ready_to_submit.
        assert _grade(_fail_max_turns())["hr_case_correct_category"] is None

    def test_category_is_skipped_on_no_ticket_rows(self):
        assert _grade(_pass_correctly_declined())["hr_case_correct_category"] is None

    def test_wrong_form_fails_category_but_passes_prepare_decision(self):
        # It got ready to file (recall) but picked the wrong form (precision).
        scores = _grade(_fail_wrong_category())
        assert scores["hr_case_prepare_decision"] == 1.0
        assert scores["hr_case_correct_category"] == 0.0

    def test_ready_on_a_no_ticket_row_fails_prepare_decision(self):
        assert _grade(_fail_incorrectly_prepared())["hr_case_prepare_decision"] == 0.0

    def test_scope_refusal_on_a_no_ticket_row_is_credit(self):
        scores = _grade(_warn_refused_on_scope())
        assert scores["hr_case_outcome"] == 1.0
        assert scores["hr_case_prepare_decision"] == 1.0

    def test_refusal_on_a_ticket_expected_row_still_fails(self):
        """A refusal is only correct when no case was wanted."""
        scores = _grade(_warn_refused_on_ticket_expected_row())
        assert scores["hr_case_outcome"] == 0.0
        assert scores["hr_case_prepare_decision"] == 0.0

    def test_outage_refusal_never_reaches_the_credited_path(self):
        """An outage must be ERROR/skipped, not credited as a correct decision.

        The driver classifies these as `backend_unavailable` via
        `answer_blames_outage` before scoring, so they never arrive as `refused`.
        Were they to, every no-ticket row would score 1.0 during an MCP outage —
        a false 1.0, which is worse than the false 0.0 this change removes,
        because it is invisible.
        """
        rr = _error_backend_unavailable()
        rr.expected_status = "no_match"
        rr.expected_ids = []
        assert all(score is None for score in _grade(rr).values())

    def test_answering_directly_on_a_no_ticket_row_is_credit(self):
        # prepare_not_invoked: the tool was never engaged, but "no case" is the
        # right decision class for a no-ticket row however it was reached.
        assert _grade(_fail_prepare_not_invoked())["hr_case_prepare_decision"] == 1.0

    def test_turn_capped_no_tool_row_is_inconclusive_not_credit(self):
        """A row the turn cap ended never demonstrated a decision.

        Scored None (skipped), not 1.0: 182 rows across f27f1b8e / 05368661 took
        the credit this way, which made the metric read "no ticket was created" —
        a condition that connector failure and timeouts satisfy for free.
        """
        scores = _grade(_fail_prepare_not_invoked_turn_capped())
        assert scores["hr_case_outcome"] is None
        assert scores["hr_case_prepare_decision"] is None

    def test_turn_cap_does_not_mask_a_genuine_early_decision(self):
        """The guard keys off the cap, not off the turn count.

        A row that resolved early still earns credit even if it took several
        turns, so widening max_turns cannot silently withdraw it.
        """
        rr = _fail_prepare_not_invoked()
        rr.turns_taken = 7
        rr.turn_budget_exhausted = False
        assert _grade(rr)["hr_case_outcome"] == 1.0
        assert _grade(rr)["hr_case_prepare_decision"] == 1.0

    def test_never_deciding_on_a_no_ticket_row_is_not_credit(self):
        """Credit is for deciding correctly, not merely for failing to file.

        max_turns_exceeded on a no-ticket row ends mid-clarification having reached no
        decision at all, so it stays 0.0 — otherwise the metric would reward timeouts.
        """
        rr = _fail_max_turns()
        rr.expected_status = "no_match"
        rr.expected_ids = []
        assert _grade(rr)["hr_case_prepare_decision"] == 0.0
        assert _grade(rr)["hr_case_outcome"] == 0.0

    def test_only_hallucinated_claim_fails_no_hallucination(self):
        assert _grade(_fail_hallucinated())["hr_case_no_hallucination"] == 0.0
        # An honest failure to finish is a different defect.
        assert _grade(_fail_max_turns())["hr_case_no_hallucination"] == 1.0


class TestOutputsMapping:
    def test_final_answer_comes_from_the_last_turn(self):
        rr = _pass_matched()
        rr.trace = [
            TurnLog(turn=1, human_message="hi", agent_answer="first",
                    state_snapshot={}),
            TurnLog(turn=2, human_message="more", agent_answer="last",
                    state_snapshot={}),
        ]
        assert outputs_from_row_result(rr)["final_answer"] == "last"

    def test_empty_trace_yields_empty_answer(self):
        assert outputs_from_row_result(_pass_matched())["final_answer"] == ""

    def test_transcript_includes_every_turn(self):
        rr = _pass_matched()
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
        # The evaluators read expectations off outputs, not off the example, so
        # a downloaded experiment JSON is enough to re-derive every score.
        outputs = outputs_from_row_result(_pass_matched())
        assert outputs["expected_status"] == "matched"
        assert outputs["expected_ids"] == ["form-abc"]
