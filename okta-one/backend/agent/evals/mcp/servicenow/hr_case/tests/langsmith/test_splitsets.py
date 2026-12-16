"""Resolving a dataset to its latest complete set of split experiments.

The point of this module is the refusal: a merge over three quarters of a
dataset, presented as a full-dataset score, is worse than no merge. So the
completeness check runs before anything is created, and these tests pin both the
happy path and every way the set can be incomplete.

The interleaving in `test_picks_parts_of_the_named_dataset_only` is the real log
shape, not a contrived one: while waiting on a cookie refresh you run train p1,
test p1, train p2, test p2 … which is exactly what `last:4` gets wrong.

Run: ``./.venv/bin/pytest evals/mcp/servicenow/hr_case/tests/langsmith/test_splitsets.py``
"""
from __future__ import annotations

from evals.mcp.servicenow.hr_case.src.langsmith.config import dataset_family_matcher
from evals.mcp.servicenow.src.langsmith.splitsets import latest_split_set


def _split(dataset: str, spec: str, experiment_id: str, *, rows: int = 89,
           logged_at: str = "2026-10-09T20:00:00Z") -> dict:
    return {
        "logged_at": logged_at, "kind": "split", "dataset": dataset,
        "split": spec, "rows": rows, "experiment_id": experiment_id,
    }


def _run(dataset: str, experiment_id: str) -> dict:
    """A whole-dataset run — never part of a split set."""
    return {
        "logged_at": "2026-10-09T20:00:00Z", "kind": "run", "dataset": dataset,
        "split": None, "rows": 30, "experiment_id": experiment_id,
    }


def _train(*runs: dict):
    return latest_split_set(list(runs), dataset_family_matcher("train"))


class TestCompleteSet:
    def test_finds_all_four_parts(self):
        found = _train(
            _split("hr-case-train-v4", "p1/4", "e1"),
            _split("hr-case-train-v4", "p2/4", "e2"),
            _split("hr-case-train-v4", "p3/4", "e3"),
            _split("hr-case-train-v4", "p4/4", "e4"),
        )
        assert found.complete
        assert found.total == 4
        assert found.experiment_ids == ["e1", "e2", "e3", "e4"]
        assert found.dataset == "hr-case-train-v4"

    def test_order_in_the_log_does_not_matter(self):
        found = _train(
            _split("hr-case-train-v4", "p3/4", "e3"),
            _split("hr-case-train-v4", "p1/4", "e1"),
            _split("hr-case-train-v4", "p4/4", "e4"),
            _split("hr-case-train-v4", "p2/4", "e2"),
        )
        assert found.experiment_ids == ["e1", "e2", "e3", "e4"]

    def test_rows_are_summed(self):
        found = _train(
            _split("hr-case-train-v4", "p1/2", "e1", rows=178),
            _split("hr-case-train-v4", "p2/2", "e2", rows=178),
        )
        assert found.rows == 356

    def test_a_multi_part_run_covers_all_its_parts_once(self):
        """`--split p1,p2/4` is one experiment answering for two indices."""
        found = _train(
            _split("hr-case-train-v4", "p1,p2/4", "e12", rows=178),
            _split("hr-case-train-v4", "p3/4", "e3"),
            _split("hr-case-train-v4", "p4/4", "e4"),
        )
        assert found.complete
        assert found.experiment_ids == ["e12", "e3", "e4"]
        assert found.rows == 178 + 89 + 89


class TestIncompleteSet:
    def test_reports_the_missing_part(self):
        found = _train(
            _split("hr-case-train-v4", "p1/4", "e1"),
            _split("hr-case-train-v4", "p2/4", "e2"),
            _split("hr-case-train-v4", "p4/4", "e4"),
        )
        assert not found.complete
        assert found.missing == [3]

    def test_reports_several_missing_parts(self):
        found = _train(_split("hr-case-train-v4", "p2/4", "e2"))
        assert found.missing == [1, 3, 4]

    def test_describe_names_the_missing_part(self):
        found = _train(
            _split("hr-case-train-v4", "p1/4", "e1"),
            _split("hr-case-train-v4", "p3/4", "e3"),
        )
        text = found.describe()
        assert "p2/4  MISSING" in text
        assert "e1" in text and "e3" in text

    def test_describe_flags_a_row_count_short_of_the_dataset(self):
        """A part run with --limit covers its slice without covering its rows."""
        found = _train(
            _split("hr-case-train-v4", "p1/2", "e1", rows=178),
            _split("hr-case-train-v4", "p2/2", "e2", rows=5),
        )
        assert found.complete
        assert "the dataset holds 356" in found.describe(expected_rows=356)

    def test_describe_confirms_a_matching_row_count(self):
        found = _train(
            _split("hr-case-train-v4", "p1/2", "e1", rows=178),
            _split("hr-case-train-v4", "p2/2", "e2", rows=178),
        )
        assert "= dataset size" in found.describe(expected_rows=356)


class TestDatasetScoping:
    def test_picks_parts_of_the_named_dataset_only(self):
        """The interleaved log a real cookie-refresh session produces."""
        found = _train(
            _split("hr-case-train-v4", "p1/4", "tr1"),
            _split("hr-case-test-v4", "p1/4", "te1", rows=58),
            _split("hr-case-train-v4", "p2/4", "tr2"),
            _split("hr-case-test-v4", "p2/4", "te2", rows=58),
            _split("hr-case-train-v4", "p3/4", "tr3"),
            _split("hr-case-test-v4", "p3/4", "te3", rows=58),
            _split("hr-case-train-v4", "p4/4", "tr4"),
            _split("hr-case-test-v4", "p4/4", "te4", rows=58),
        )
        assert found.experiment_ids == ["tr1", "tr2", "tr3", "tr4"]

    def test_test_alias_does_not_match_train(self):
        runs = [_split("hr-case-train-v4", "p1/4", "tr1")]
        assert latest_split_set(runs, dataset_family_matcher("test")) is None

    def test_an_alias_matches_the_whole_family(self):
        """`train` finds -v4 today and -v5 after the next upload."""
        found = _train(
            _split("hr-case-train-v5", "p1/2", "a"),
            _split("hr-case-train-v5", "p2/2", "b"),
        )
        assert found.dataset == "hr-case-train-v5"

    def test_a_concrete_name_matches_only_itself(self):
        """Naming -v4 must never pull in a part of -v3."""
        runs = [
            _split("hr-case-train-v3", "p1/2", "old1"),
            _split("hr-case-train-v3", "p2/2", "old2"),
            _split("hr-case-train-v4", "p1/2", "new1"),
        ]
        found = latest_split_set(runs, dataset_family_matcher("hr-case-train-v4"))
        assert found.dataset == "hr-case-train-v4"
        assert found.missing == [2]

    def test_unknown_dataset_finds_nothing(self):
        runs = [_split("hr-case-train-v4", "p1/4", "e1")]
        assert latest_split_set(runs, dataset_family_matcher("hr-case-nope")) is None


class TestLatestWins:
    def test_a_rerun_part_supersedes_the_earlier_one(self):
        found = _train(
            _split("hr-case-train-v4", "p1/2", "old", logged_at="2026-10-09T10:00:00Z"),
            _split("hr-case-train-v4", "p2/2", "e2", logged_at="2026-10-09T11:00:00Z"),
            _split("hr-case-train-v4", "p1/2", "new", logged_at="2026-10-09T12:00:00Z"),
        )
        assert found.experiment_ids == ["new", "e2"]

    def test_the_newest_run_fixes_the_part_count(self):
        """Re-splitting into 2 abandons the old 4-part campaign, not merges with it."""
        found = _train(
            _split("hr-case-train-v4", "p1/4", "q1"),
            _split("hr-case-train-v4", "p2/4", "q2"),
            _split("hr-case-train-v4", "p3/4", "q3"),
            _split("hr-case-train-v4", "p4/4", "q4"),
            _split("hr-case-train-v4", "p1/2", "h1"),
        )
        assert found.total == 2
        assert found.experiment_ids == ["h1"]
        assert found.missing == [2]

    def test_the_newest_run_fixes_the_dataset_version(self):
        found = _train(
            _split("hr-case-train-v3", "p1/2", "old1"),
            _split("hr-case-train-v3", "p2/2", "old2"),
            _split("hr-case-train-v4", "p1/2", "new1"),
        )
        assert found.dataset == "hr-case-train-v4"
        assert found.missing == [2]


class TestIgnoredRecords:
    def test_whole_dataset_runs_are_not_split_parts(self):
        assert _train(_run("hr-case-train-v4", "whole")) is None

    def test_a_split_without_an_experiment_id_is_skipped(self):
        record = _split("hr-case-train-v4", "p1/2", "e1")
        record["experiment_id"] = None
        assert _train(record) is None

    def test_an_unparseable_split_spec_is_skipped(self):
        good = _split("hr-case-train-v4", "p1/2", "e1")
        bad = _split("hr-case-train-v4", "garbage", "e2")
        found = _train(good, bad)
        assert found is not None
        assert found.experiment_ids == ["e1"]

    def test_an_empty_log_finds_nothing(self):
        assert latest_split_set([], dataset_family_matcher("train")) is None

    def test_a_combined_record_is_not_a_part(self):
        """Merging twice must not fold the previous merged view back in."""
        combined = {
            "logged_at": "2026-10-09T23:00:00Z", "kind": "combined",
            "dataset": "hr-case-train-v4", "split": None, "rows": 356,
            "experiment_id": "merged",
        }
        found = _train(
            _split("hr-case-train-v4", "p1/2", "e1"),
            _split("hr-case-train-v4", "p2/2", "e2"),
            combined,
        )
        assert found.experiment_ids == ["e1", "e2"]
