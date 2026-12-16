"""Tests for the HR-case evaluator suite and its threshold gate.

Focus is on the two silent-pass failure modes the old ``run_local.py`` had — an
unconfigured threshold key and an empty evaluator selection — because both
reported a green run over zero real signal.
"""
from __future__ import annotations

import pytest

from evals.mcp.servicenow.hr_case.src.langsmith import columns as ls_columns
from evals.mcp.servicenow.hr_case.src.langsmith import suite as ls_suite
from evals.mcp.servicenow.hr_case.src.langsmith.config import PASS_THRESHOLDS


class TestSelect:
    def test_no_filter_returns_full_suite(self):
        assert ls_suite.select() == list(ls_suite.EVALUATORS)
        assert ls_suite.select(None) == list(ls_suite.EVALUATORS)

    def test_filter_matches_by_substring(self):
        chosen = ls_suite.select(["category"])
        assert [fn.__name__ for fn in chosen] == ["hr_case_correct_category"]

    def test_filter_is_case_insensitive(self):
        assert [fn.__name__ for fn in ls_suite.select(["OUTCOME"])] == ["hr_case_outcome"]

    def test_multiple_filters_union(self):
        names = [fn.__name__ for fn in ls_suite.select(["outcome", "hallucination"])]
        assert names == ["hr_case_outcome", "hr_case_no_hallucination"]

    def test_unmatched_filter_raises_rather_than_running_nothing(self):
        # An empty suite used to produce zero score rows and an "Overall: PASS".
        with pytest.raises(ValueError, match="matched none"):
            ls_suite.select(["nonexistent-evaluator"])


class TestWithColumnReporters:
    def test_appends_the_diagnostic_reporters_to_the_graded_suite(self):
        names = [fn.__name__ for fn in ls_suite.with_column_reporters(ls_suite.EVALUATORS)]
        assert names[:len(ls_suite.EVALUATOR_NAMES)] == list(ls_suite.EVALUATOR_NAMES)
        assert names[len(ls_suite.EVALUATOR_NAMES):] == \
            [fn.__name__ for fn in ls_columns.COLUMN_REPORTERS]

    def test_survives_an_evaluators_filter(self):
        # --evaluators must not be able to drop the columns: they are not metrics.
        names = [fn.__name__ for fn in
                 ls_suite.with_column_reporters(ls_suite.select(["outcome"]))]
        assert names == ["hr_case_outcome"] + [
            fn.__name__ for fn in ls_columns.COLUMN_REPORTERS
        ]

    def test_does_not_duplicate_already_present_reporters(self):
        once = ls_suite.with_column_reporters(ls_suite.EVALUATORS)
        assert ls_suite.with_column_reporters(once) == once

    def test_reporters_are_not_part_of_the_graded_suite(self):
        # Being in EVALUATORS would demand a threshold and fail the run without one.
        assert not set(ls_columns.COLUMN_REPORTERS) & set(ls_suite.EVALUATORS)


class TestGate:
    def test_all_metrics_at_threshold_passes(self):
        scores = {key: [threshold] for key, threshold in PASS_THRESHOLDS.items()}
        assert ls_suite.gate(scores) is True

    def test_one_metric_below_threshold_fails(self):
        scores = {key: [threshold] for key, threshold in PASS_THRESHOLDS.items()}
        scores["hr_case_outcome"] = [PASS_THRESHOLDS["hr_case_outcome"] - 0.01]
        assert ls_suite.gate(scores) is False

    def test_empty_scores_fails(self):
        # Nothing graded is not a pass.
        assert ls_suite.gate({}) is False

    def test_mean_is_what_is_compared_not_individual_scores(self):
        # Threshold 0.80: three 1.0s and one 0.0 → mean 0.75 → FAIL.
        assert ls_suite.gate({"hr_case_outcome": [1.0, 1.0, 1.0, 0.0]}) is False
        # Four 1.0s and one 0.0 → mean 0.80 → PASS (>= is inclusive).
        assert ls_suite.gate({"hr_case_outcome": [1.0, 1.0, 1.0, 1.0, 0.0]}) is True

    def test_unknown_key_fails_instead_of_silently_passing(self):
        # run_local.py used PASS_THRESHOLDS.get(key, 0.0), so any unconfigured
        # evaluator auto-passed. A perfect score must not rescue an unknown key.
        assert ls_suite.gate({"totally_new_metric": [1.0]}) is False

    def test_unknown_key_fails_the_whole_gate(self):
        scores = {key: [threshold] for key, threshold in PASS_THRESHOLDS.items()}
        scores["totally_new_metric"] = [1.0]
        assert ls_suite.gate(scores) is False


class TestPrintScoreTable:
    def test_agrees_with_gate(self, capsys):
        scores = {key: [threshold] for key, threshold in PASS_THRESHOLDS.items()}
        assert ls_suite.print_score_table(scores) is ls_suite.gate(scores) is True
        capsys.readouterr()

        scores["hr_case_outcome"] = [0.0]
        assert ls_suite.print_score_table(scores) is ls_suite.gate(scores) is False
        capsys.readouterr()

    def test_unknown_key_is_flagged_in_output(self, capsys):
        ls_suite.print_score_table({"totally_new_metric": [1.0]})
        out = capsys.readouterr().out
        assert "no threshold configured" in out
        assert "Overall: FAIL" in out

    def test_empty_scores_says_nothing_was_graded(self, capsys):
        assert ls_suite.print_score_table({}) is False
        out = capsys.readouterr().out
        assert "nothing was graded" in out.lower()
        assert "Overall: FAIL" in out

    def test_reports_sample_count_per_metric(self, capsys):
        ls_suite.print_score_table({"hr_case_outcome": [1.0, 1.0, 0.0]})
        assert "n=3" in capsys.readouterr().out


def test_every_evaluator_has_a_configured_threshold():
    """A new evaluator added to the suite must come with a threshold."""
    assert set(ls_suite.EVALUATOR_NAMES) <= set(PASS_THRESHOLDS)


def test_no_threshold_without_an_evaluator():
    """A stale threshold key means a metric that will never be produced."""
    assert set(PASS_THRESHOLDS) <= set(ls_suite.EVALUATOR_NAMES)
