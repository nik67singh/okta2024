"""A merged or combined experiment must report the scores a reader would compute.

The summary is the number people act on, so it has to agree with
``analyze_experiment.py`` reading the same experiment back. It didn't: the merge
summed every feedback row while the analyzer keeps one score per (run, key), so a
LangSmith duplicate inflated ``n`` above the row count and pulled the mean toward
the duplicated rows. In experiment ``…-merged-2d5c5692`` that showed up as
``n=322`` on a 350-row set holding 317 real scores.

Two merge shapes, opposite duplicate rules:

``merge_experiments`` (re-run)   later wins  — the re-run row supersedes the
                                               source row it replaces.
``combine_experiments`` (split)  first wins  — a repeat means the same part ran
                                               twice, so either copy is equally
                                               good and only one may be counted.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

import pytest

from evals.mcp.servicenow.hr_case.src.langsmith.combine import combine_split_experiments
from evals.mcp.servicenow.src.langsmith.experiments import (
    combine_experiments,
    merge_experiments,
)


@dataclass
class _Feedback:
    key: str
    score: float | None
    run_id: str = ""
    value: object = None
    comment: str | None = None
    correction: object = None


@dataclass
class _Run:
    id: str
    reference_example_id: str
    session_id: str = "sess"
    name: str = "target"
    run_type: str = "chain"
    inputs: dict = field(default_factory=dict)
    outputs: dict = field(default_factory=dict)
    error: str | None = None
    start_time: object = None
    end_time: object = None
    extra: dict = field(default_factory=dict)
    tags: list = field(default_factory=list)


@dataclass
class _Project:
    id: str
    name: str
    reference_dataset_id: str | None = "ds-1"
    url: str | None = None
    metadata: dict = field(default_factory=dict)


class _FakeClient:
    """Minimal stand-in for ``langsmith.Client`` covering the merge path."""

    def __init__(self, runs_by_project: dict[str, list[_Run]],
                 feedback: dict[str, list[_Feedback]],
                 projects: dict[str, _Project] | None = None) -> None:
        self._runs = runs_by_project
        self._feedback = feedback
        self.created_feedback: list[tuple[str, str, float | None]] = []
        self._projects = projects if projects is not None else {
            "src": _Project(id="src", name="source-exp"),
            "rerun": _Project(id="rerun", name="rerun-exp"),
        }

    def read_project(self, *, project_id=None, project_name=None):
        if project_id is not None:
            return self._projects[project_id]
        return self._projects[project_name]

    def list_runs(self, *, project_id, is_root=True):
        return list(self._runs.get(project_id, []))

    def list_feedback(self, *, run_ids):
        out = []
        for run_id in run_ids:
            out.extend(self._feedback.get(str(run_id), []))
        return out

    def create_project(self, *, project_name, reference_dataset_id=None,
                       description=None, metadata=None):
        self._projects[project_name] = _Project(
            id=f"merged-{uuid.uuid4().hex[:6]}", name=project_name,
            reference_dataset_id=reference_dataset_id, metadata=metadata or {},
        )

    def create_run(self, *args, **kwargs):
        return None

    def create_feedback(self, run_id, *, key, score=None, **kwargs):
        self.created_feedback.append((str(run_id), key, score))

    def flush(self):
        return None


def _build(duplicate_on: str | None = None) -> _FakeClient:
    """Two source rows + one re-run row, optionally with a duplicated feedback."""
    src_runs = [_Run(id="r1", reference_example_id="ex1"),
                _Run(id="r2", reference_example_id="ex2")]
    rerun_runs = [_Run(id="r3", reference_example_id="ex2")]

    feedback = {
        "r1": [_Feedback("hr_case_outcome", 1.0, run_id="r1")],
        "r3": [_Feedback("hr_case_outcome", 0.0, run_id="r3")],
    }
    if duplicate_on:
        feedback[duplicate_on] = feedback[duplicate_on] + [
            _Feedback("hr_case_outcome", feedback[duplicate_on][0].score,
                      run_id=duplicate_on)
        ]
    return _FakeClient({"src": src_runs, "rerun": rerun_runs}, feedback)


class TestMergeScoring:
    def test_rerun_row_replaces_its_source_counterpart(self):
        client = _build()
        merged = merge_experiments(client, "src", "rerun", log=lambda *_: None)
        # ex2 came from the re-run; ex1 was carried over.
        assert (merged.kept, merged.replaced) == (1, 1)
        assert sorted(merged.scores["hr_case_outcome"]) == [0.0, 1.0]

    def test_duplicate_feedback_is_counted_once(self):
        """One score per (run, key), matching analyze_experiment.py's dedup."""
        client = _build(duplicate_on="r1")
        merged = merge_experiments(client, "src", "rerun", log=lambda *_: None)
        scores = merged.scores["hr_case_outcome"]
        assert len(scores) == 2, f"expected 2 scores for 2 rows, got {scores}"
        assert sum(scores) / len(scores) == 0.5

    def test_n_never_exceeds_the_row_count(self):
        client = _build(duplicate_on="r3")
        merged = merge_experiments(client, "src", "rerun", log=lambda *_: None)
        rows = merged.kept + merged.replaced
        for key, scores in merged.scores.items():
            assert len(scores) <= rows, f"{key}: n={len(scores)} > {rows} rows"

    def test_skipped_scores_are_excluded_from_the_mean(self):
        """score=None means "not graded" — it must not count as a zero."""
        client = _build()
        client._feedback["r1"] = [_Feedback("hr_case_outcome", None, run_id="r1")]
        merged = merge_experiments(client, "src", "rerun", log=lambda *_: None)
        assert merged.scores["hr_case_outcome"] == [0.0]

    def test_original_feedback_is_reattached_to_the_copied_runs(self):
        """Including duplicates — the copy must preserve what LangSmith holds.

        The dedup is a reporting decision, not a reason to drop feedback rows from
        the merged experiment.
        """
        client = _build(duplicate_on="r1")
        merge_experiments(client, "src", "rerun", log=lambda *_: None)
        assert len(client.created_feedback) == 3


def _build_splits(
    overlap: bool = False, different_datasets: bool = False,
) -> _FakeClient:
    """Three split experiments covering ex1..ex4, optionally malformed.

    ``overlap=True`` repeats ex2 in the third part, the shape produced by running
    the same ``--split`` twice. ``different_datasets=True`` points one part at a
    second dataset, which must be refused.
    """
    runs = {
        "p1": [_Run(id="a1", reference_example_id="ex1", session_id="p1")],
        "p2": [_Run(id="b1", reference_example_id="ex2", session_id="p2")],
        "p3": [_Run(id="c1", reference_example_id="ex3", session_id="p3"),
               _Run(id="c2", reference_example_id="ex4", session_id="p3")],
    }
    if overlap:
        runs["p3"].append(_Run(id="c3", reference_example_id="ex2", session_id="p3"))
    feedback = {
        "a1": [_Feedback("hr_case_outcome", 1.0, run_id="a1")],
        "b1": [_Feedback("hr_case_outcome", 0.0, run_id="b1")],
        "c1": [_Feedback("hr_case_outcome", 1.0, run_id="c1")],
        "c2": [_Feedback("hr_case_outcome", 1.0, run_id="c2")],
        "c3": [_Feedback("hr_case_outcome", 0.0, run_id="c3")],
    }
    projects = {
        "p1": _Project(id="p1", name="hr-case-run-p1"),
        "p2": _Project(id="p2", name="hr-case-run-p2"),
        "p3": _Project(
            id="p3", name="hr-case-run-p3",
            reference_dataset_id="ds-2" if different_datasets else "ds-1",
        ),
    }
    return _FakeClient(runs, feedback, projects)


class TestCombineExperiments:
    def test_all_rows_from_every_split_land_in_one_experiment(self):
        client = _build_splits()
        result = combine_experiments(client, ["p1", "p2", "p3"], log=lambda *_: None)
        assert result.rows == 4
        assert result.per_source == {"p1": 1, "p2": 1, "p3": 2}
        assert result.duplicates == 0

    def test_combined_scores_are_the_full_dataset_scores(self):
        client = _build_splits()
        result = combine_experiments(client, ["p1", "p2", "p3"], log=lambda *_: None)
        scores = result.scores["hr_case_outcome"]
        assert sorted(scores) == [0.0, 1.0, 1.0, 1.0]
        assert sum(scores) / len(scores) == 0.75

    def test_a_repeated_row_keeps_the_first_occurrence(self):
        """Opposite of merge_experiments' later-wins rule.

        Here a repeat means the same part ran twice, so the earlier result is as
        good as the later one — and double-counting it would skew the mean.
        """
        client = _build_splits(overlap=True)
        result = combine_experiments(client, ["p1", "p2", "p3"], log=lambda *_: None)
        assert result.rows == 4
        assert result.duplicates == 1
        # ex2's score came from p2 (0.0), not from p3's duplicate.
        assert sorted(result.scores["hr_case_outcome"]) == [0.0, 1.0, 1.0, 1.0]

    def test_n_never_exceeds_the_row_count(self):
        client = _build_splits(overlap=True)
        result = combine_experiments(client, ["p1", "p2", "p3"], log=lambda *_: None)
        for key, scores in result.scores.items():
            assert len(scores) <= result.rows, f"{key}: n={len(scores)} > {result.rows}"

    def test_mixing_datasets_is_refused(self):
        client = _build_splits(different_datasets=True)
        with pytest.raises(ValueError, match="different datasets"):
            combine_experiments(client, ["p1", "p2", "p3"], log=lambda *_: None)

    def test_fewer_than_two_experiments_is_refused(self):
        client = _build_splits()
        with pytest.raises(ValueError, match="at least 2"):
            combine_experiments(client, ["p1"], log=lambda *_: None)

    def test_provenance_is_recorded_on_the_combined_experiment(self):
        client = _build_splits()
        result = combine_experiments(client, ["p1", "p2", "p3"], log=lambda *_: None)
        meta = client._projects[result.merged_name].metadata
        assert meta["combined_from_experiment_ids"] == ["p1", "p2", "p3"]
        assert meta["combined_row_counts"] == {"p1": 1, "p2": 1, "p3": 2}

    def test_feedback_is_reattached_to_every_copied_row(self):
        client = _build_splits()
        combine_experiments(client, ["p1", "p2", "p3"], log=lambda *_: None)
        assert len(client.created_feedback) == 4


@dataclass
class _Dataset:
    id: str
    name: str


class _FakeClientWithDataset(_FakeClient):
    """Adds the ``read_dataset`` lookup the policy layer uses."""

    def __init__(self, *args, dataset_name: str = "hr-case-train-v4", **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._dataset_name = dataset_name

    def read_dataset(self, *, dataset_id=None, dataset_name=None):
        return _Dataset(id=str(dataset_id or "ds-1"), name=self._dataset_name)


def _build_splits_with_dataset(dataset_name: str = "hr-case-train-v4"):
    base = _build_splits()
    return _FakeClientWithDataset(
        base._runs, base._feedback, base._projects, dataset_name=dataset_name,
    )


class TestCombineSplitExperiments:
    """The policy layer: thresholds, the dataset guard, and what it reports back."""

    def test_reports_the_dataset_the_parts_covered(self):
        """`--list-runs` shows a combined row by dataset; a None there is unreadable."""
        client = _build_splits_with_dataset("hr-case-train-v4")
        outcome = combine_split_experiments(
            ["p1", "p2", "p3"], client=client, log=lambda *_: None,
        )
        assert outcome.dataset == "hr-case-train-v4"

    def test_combining_another_cases_experiments_is_refused(self):
        client = _build_splits_with_dataset("it-case-train")
        with pytest.raises(RuntimeError, match="only combines HR-case"):
            combine_split_experiments(
                ["p1", "p2", "p3"], client=client, log=lambda *_: None,
            )

    def test_passed_reflects_the_combined_score(self):
        """0.75 outcome is below the 0.80 threshold, so the whole must fail."""
        client = _build_splits_with_dataset()
        outcome = combine_split_experiments(
            ["p1", "p2", "p3"], client=client, log=lambda *_: None,
        )
        assert outcome.rows == 4
        assert outcome.passed is False
