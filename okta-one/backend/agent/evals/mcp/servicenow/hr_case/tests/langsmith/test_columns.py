"""Tests for the non-graded diagnostic experiment columns.

Two invariants matter here:

  * the column values are *labels*, and every no-value case has a distinct one —
    a blank cell in the LangSmith table is indistinguishable from a bug in the
    eval, which is the whole reason these columns exist; and
  * the reporters can never affect pass/fail. They carry ``score=None`` and no
    threshold, so ``runner._aggregate`` must drop them and the gate must never see
    their keys.
"""
from __future__ import annotations

from evals.mcp.servicenow.hr_case.src.langsmith import columns as ls_columns
from evals.mcp.servicenow.hr_case.src.langsmith.config import PASS_THRESHOLDS
from evals.mcp.servicenow.hr_case.src.langsmith.runner import _aggregate


class _Run:
    """Attribute-access stand-in for ``langsmith.schemas.Run``."""

    def __init__(self, outputs):
        self.outputs = outputs


def _final_status(outputs):
    return ls_columns.final_status_column(_Run(outputs), None)


def _expected_form_name(outputs):
    return ls_columns.expected_form_name_column(_Run(outputs), None)


def _output_form_name(outputs):
    return ls_columns.output_form_name_column(_Run(outputs), None)


class TestFinalStatusColumn:
    def test_value_is_the_rows_final_status(self):
        result = _final_status({
            "final_status": "prepare_ready_ok", "row_status": "PASS",
            "expected_status": "matched", "prepare_status": "ready_to_submit",
            "prepare_form_id": "abc123",
        })
        assert result.key == "final_status"
        assert result.value == "prepare_ready_ok"
        assert result.score is None

    def test_comment_carries_the_expectation_and_the_prepare_decision(self):
        comment = _final_status({
            "final_status": "wrong_category", "row_status": "FAIL",
            "expected_status": "matched", "prepare_status": "ready_to_submit",
            "prepare_form_id": "abc123",
        }).comment
        assert "FAIL" in comment
        assert "expected matched" in comment
        assert "ready_to_submit" in comment
        assert "abc123" in comment

    def test_infrastructure_failure_is_labelled_agent_error(self):
        # Re-runnable with --rerun-experiment; must not read as a graded outcome.
        assert _final_status({"_agent_error": True, "error": "Token has expired"}).value \
            == ls_columns.AGENT_ERROR_STATUS

    def test_status_wins_over_the_error_flag(self):
        # prepare_tool_error rows carry both — the specific label is the useful one.
        assert _final_status(
            {"final_status": "prepare_tool_error", "_agent_error": True}
        ).value == "prepare_tool_error"

    def test_no_status_and_no_error_flag_is_unknown_not_blank(self):
        assert _final_status({}).value == ls_columns.UNKNOWN_STATUS

    def test_tolerates_outputs_being_none(self):
        assert _final_status(None).value == ls_columns.UNKNOWN_STATUS


class TestExpectedFormNameColumn:
    def test_value_is_the_datasets_form_name(self):
        result = _expected_form_name({
            "expected_status": "matched", "form_name": "Leave of Absence",
            "expected_ids": ["right1"],
        })
        assert result.key == "expected_form_name"
        assert result.value == "Leave of Absence"
        assert result.score is None

    def test_comment_carries_the_expected_status_and_ids(self):
        comment = _expected_form_name({
            "expected_status": "matched", "form_name": "Leave of Absence",
            "expected_ids": ["right1", "right2"],
        }).comment
        assert "expected matched" in comment
        assert "right1, right2" in comment

    def test_no_ticket_rows_say_no_form_is_expected(self):
        # no_match / redirect rows carry no form on purpose — not missing truth.
        for expected_status in ("no_match", "redirect_to_people_portal"):
            assert _expected_form_name({"expected_status": expected_status}).value \
                == ls_columns.NO_TICKET_EXPECTED

    def test_ids_without_a_name_show_the_ids(self):
        assert _expected_form_name(
            {"expected_status": "matched", "expected_ids": ["right1", "right2"]}
        ).value == "(unnamed form right1, right2)"

    def test_ticket_expected_with_no_ground_truth_is_flagged(self):
        # A dataset gap: the row can never be graded on category.
        assert _expected_form_name({"expected_status": "matched"}).value \
            == ls_columns.NO_EXPECTED_FORM

    def test_defaults_to_matched_when_expected_status_is_absent(self):
        # Same default the evaluators use, so the column agrees with the grade.
        assert _expected_form_name(None).value == ls_columns.NO_EXPECTED_FORM

    def test_does_not_fall_back_to_the_matched_form(self):
        # Showing prepare_form_name here would make every row look correct.
        assert _expected_form_name({
            "expected_status": "matched", "prepare_form_name": "General Inquiry",
        }).value == ls_columns.NO_EXPECTED_FORM


class TestOutputFormNameColumn:
    def test_value_is_the_form_prepare_hr_case_matched(self):
        result = _output_form_name({
            "prepare_form_name": "Leave of Absence", "prepare_form_id": "abc123",
            "expected_ids": ["abc123"], "form_name": "Leave of Absence",
        })
        assert result.key == "output_form_name"
        assert result.value == "Leave of Absence"
        assert result.score is None

    def test_comment_contrasts_matched_id_with_the_expected_ids(self):
        comment = _output_form_name({
            "prepare_form_name": "Payroll Question", "prepare_form_id": "wrong1",
            "expected_ids": ["right1", "right2"], "form_name": "Leave of Absence",
        }).comment
        assert "wrong1" in comment
        assert "right1, right2" in comment
        assert "Leave of Absence" in comment

    def test_form_id_without_a_name_still_shows_the_id(self):
        assert _output_form_name({"prepare_form_id": "abc123"}).value \
            == "(unnamed form abc123)"

    def test_no_form_at_all_says_so(self):
        # Correct behaviour on no_match / redirect rows, so it must read as a
        # deliberate outcome rather than missing data.
        assert _output_form_name({"final_status": "correctly_redirected"}).value \
            == ls_columns.NO_FORM

    def test_tolerates_outputs_being_none(self):
        assert _output_form_name(None).value == ls_columns.NO_FORM

    def test_does_not_fall_back_to_the_expected_form_name(self):
        # form_name is the *dataset's* expectation; showing it here would make a
        # missed match look like a hit.
        assert _output_form_name({"form_name": "Leave of Absence"}).value \
            == ls_columns.NO_FORM


class TestCannotAffectScoring:
    def test_no_reporter_key_has_a_threshold(self):
        assert not set(ls_columns.COLUMN_KEYS) & set(PASS_THRESHOLDS)

    def test_reporters_are_dropped_by_score_aggregation(self):
        outputs = {"final_status": "prepare_ready_ok", "prepare_form_name": "LOA"}
        results = ls_columns.column_results(outputs)
        scores, agent_errors = _aggregate([
            {"run": _Run(outputs), "evaluation_results": {"results": results}},
        ])
        assert scores == {}
        assert agent_errors == 0

    def test_every_reporter_scores_none(self):
        assert all(r.score is None for r in ls_columns.column_results({}))


def test_column_results_covers_every_key_in_emission_order():
    # Verdict first, then expected vs. actual form side by side.
    assert list(ls_columns.COLUMN_KEYS) == [
        "final_status", "expected_form_name", "output_form_name",
    ]
    assert [r.key for r in ls_columns.column_results({})] == list(ls_columns.COLUMN_KEYS)
    assert [fn.__name__ for fn in ls_columns.COLUMN_REPORTERS] == [
        f"{key}_column" for key in ls_columns.COLUMN_KEYS
    ]


def test_the_two_form_columns_read_as_a_pair_on_a_wrong_category_row():
    outputs = {
        "final_status": "wrong_category", "expected_status": "matched",
        "form_name": "Leave of Absence", "expected_ids": ["right1"],
        "prepare_form_name": "General Inquiry", "prepare_form_id": "wrong1",
    }
    values = {r.key: r.value for r in ls_columns.column_results(outputs)}
    assert values["expected_form_name"] == "Leave of Absence"
    assert values["output_form_name"] == "General Inquiry"


def test_values_are_marked_freeform():
    # Without this LangSmith treats a new key as continuous and renders no value.
    # Not "categorical": the API rejects that without an enumerated category list.
    for result in ls_columns.column_results({"final_status": "prepare_ready_ok"}):
        assert result.feedback_config == {"type": "freeform"}
