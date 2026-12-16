"""Tests for score aggregation and the EvalOutcome contract.

The regression pinned here: ``run_local.py`` counted agent errors behind an
``isinstance(row["run"], dict)`` guard, but ``ExperimentResultRow["run"]`` is a
``langsmith.schemas.Run`` pydantic model — never a dict. The guard was always
False, so the counter stayed at 0 and the "examples skipped" warning never
printed, no matter how many rows errored out.
"""
from __future__ import annotations

from evals.mcp.servicenow.hr_case.src.langsmith.runner import EvalOutcome, _aggregate
from evals.mcp.servicenow.hr_case.src.langsmith.config import PASS_THRESHOLDS


class _Run:
    """Attribute-access stand-in for ``langsmith.schemas.Run`` — deliberately NOT
    a dict, which is the whole point of the regression."""

    def __init__(self, outputs):
        self.outputs = outputs


class _Result:
    def __init__(self, key, score):
        self.key = key
        self.score = score


def _row(outputs, results=()):
    return {
        "run": _Run(outputs),
        "evaluation_results": {"results": list(results)},
    }


class TestAggregate:
    def test_collects_scores_by_key(self):
        rows = [
            _row({"final_status": "prepare_ready_ok"},
                 [_Result("hr_case_outcome", 1.0), _Result("hr_case_outcome_x", 0.5)]),
            _row({"final_status": "wrong_category"},
                 [_Result("hr_case_outcome", 0.0)]),
        ]
        scores, _ = _aggregate(rows)
        assert scores["hr_case_outcome"] == [1.0, 0.0]
        assert scores["hr_case_outcome_x"] == [0.5]

    def test_skips_none_scores(self):
        # score=None is "not applicable" (e.g. category on a no-ticket row) and
        # must not be folded in as a zero.
        scores, _ = _aggregate([
            _row({"final_status": "correctly_declined"},
                 [_Result("hr_case_correct_category", None),
                  _Result("hr_case_outcome", 1.0)]),
        ])
        assert "hr_case_correct_category" not in scores
        assert scores["hr_case_outcome"] == [1.0]

    def test_counts_agent_errors_on_a_pydantic_run(self):
        """The regression: a non-dict run object must still be inspected."""
        rows = [
            _row({"_agent_error": True, "error": "token expired"}),
            _row({"final_status": "prepare_ready_ok"},
                 [_Result("hr_case_outcome", 1.0)]),
        ]
        _, agent_errors = _aggregate(rows)
        assert agent_errors == 1

    def test_empty_outputs_counts_as_an_error(self):
        # A target that raised leaves no outputs at all.
        _, agent_errors = _aggregate([_row({}), _row(None)])
        assert agent_errors == 2

    def test_healthy_rows_count_zero_errors(self):
        _, agent_errors = _aggregate([
            _row({"final_status": "prepare_ready_ok"}),
            _row({"final_status": "wrong_category"}),
        ])
        assert agent_errors == 0

    def test_missing_evaluation_results_is_tolerated(self):
        scores, agent_errors = _aggregate([{"run": _Run({"final_status": "x"})}])
        assert scores == {}
        assert agent_errors == 0

    def test_empty_input(self):
        assert _aggregate([]) == ({}, 0)


class TestEvalOutcome:
    def test_passed_is_derived_from_scores(self):
        outcome = EvalOutcome(
            experiment_name="exp", experiment_id="id",
            scores={key: [threshold] for key, threshold in PASS_THRESHOLDS.items()},
            total=4,
        )
        assert outcome.passed is True

    def test_passed_reflects_a_failing_metric(self):
        scores = {key: [threshold] for key, threshold in PASS_THRESHOLDS.items()}
        scores["hr_case_outcome"] = [0.0]
        assert EvalOutcome("exp", "id", scores, total=4).passed is False

    def test_no_scores_does_not_pass(self):
        assert EvalOutcome("exp", "id", {}, total=0).passed is False

    def test_note_is_absent_without_errors(self):
        assert EvalOutcome("exp", "id", {}, agent_errors=0, total=10).note is None

    def test_note_reports_the_skipped_count_and_the_remedy(self):
        note = EvalOutcome("exp", "id", {}, agent_errors=3, total=10).note
        assert "3/10" in note
        assert "--rerun-experiment" in note
