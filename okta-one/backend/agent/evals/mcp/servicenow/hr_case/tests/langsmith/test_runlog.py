"""The run log is bookkeeping, so it must never cost a run.

Every write is best-effort: by the time a record is appended the run has already
spent real MCP calls and minutes of wall clock, so a full disk or an unwritable
path has to degrade to a warning rather than raise. The other half of the
contract is that ``--merge-experiments last:N`` reads this file, so the records
it writes have to carry the experiment id and the split that produced them.
"""
from __future__ import annotations

import json

import pytest

from evals.mcp.servicenow.src.langsmith.runlog import (
    RUN_LOG_NAME,
    format_runs,
    log_run,
    read_runs,
    run_log_path,
)


class TestRunLogPath:
    def test_defaults_to_runs_json_under_the_logs_dir(self, tmp_path):
        assert run_log_path(tmp_path) == tmp_path / RUN_LOG_NAME

    def test_env_override_wins(self, tmp_path, monkeypatch):
        monkeypatch.setenv("EVAL_RUN_LOG", str(tmp_path / "elsewhere.json"))
        assert run_log_path(tmp_path) == tmp_path / "elsewhere.json"

    def test_quoted_env_value_is_stripped(self, tmp_path, monkeypatch):
        # Same .env quoting trap that broke the /auth/me URL.
        monkeypatch.setenv("EVAL_RUN_LOG", f'"{tmp_path / "q.json"}"')
        assert run_log_path(tmp_path) == tmp_path / "q.json"


class TestLogRun:
    def test_appends_records_in_order(self, tmp_path):
        for part in (1, 2):
            log_run(tmp_path, kind="split", experiment_id=f"exp-{part}",
                    dataset="hr-case-train", split=f"p{part}/4", rows=77)
        runs = read_runs(tmp_path)
        assert [r["experiment_id"] for r in runs] == ["exp-1", "exp-2"]
        assert [r["split"] for r in runs] == ["p1/4", "p2/4"]

    def test_scores_are_collapsed_to_mean_and_n(self, tmp_path):
        log_run(tmp_path, kind="run", experiment_id="e1",
                scores={"hr_case_outcome": [1.0, 0.0, 1.0, 1.0]})
        record = read_runs(tmp_path)[-1]
        assert record["scores"]["hr_case_outcome"] == {"mean": 0.75, "n": 4}

    def test_non_numeric_scores_are_dropped(self, tmp_path):
        # score=None means "skipped" — it must not become a 0.0 in the log.
        log_run(tmp_path, kind="run", experiment_id="e1",
                scores={"a": [1.0, None, 0.0], "b": [None]})
        scores = read_runs(tmp_path)[-1]["scores"]
        assert scores["a"] == {"mean": 0.5, "n": 2}
        assert "b" not in scores

    def test_creates_the_logs_directory(self, tmp_path):
        target = tmp_path / "not" / "there" / "yet"
        assert log_run(target, kind="run", experiment_id="e1") is not None
        assert (target / RUN_LOG_NAME).exists()

    def test_file_is_valid_json_with_a_runs_key(self, tmp_path):
        log_run(tmp_path, kind="run", experiment_id="e1")
        data = json.loads((tmp_path / RUN_LOG_NAME).read_text())
        assert isinstance(data, dict) and isinstance(data["runs"], list)

    def test_history_is_capped_oldest_first(self, tmp_path, monkeypatch):
        monkeypatch.setenv("EVAL_RUN_LOG_MAX", "3")
        for i in range(5):
            log_run(tmp_path, kind="run", experiment_id=f"e{i}")
        runs = read_runs(tmp_path)
        assert [r["experiment_id"] for r in runs] == ["e2", "e3", "e4"]

    def test_combined_record_keeps_its_sources(self, tmp_path):
        log_run(tmp_path, kind="combined", experiment_id="merged-1",
                combined_from=["a", "b", "c"], rows=139)
        record = read_runs(tmp_path)[-1]
        assert record["combined_from"] == ["a", "b", "c"]
        assert record["kind"] == "combined"

    def test_extra_fields_are_merged_in(self, tmp_path):
        log_run(tmp_path, kind="combined", experiment_id="m",
                extra={"duplicates_dropped": 4})
        assert read_runs(tmp_path)[-1]["duplicates_dropped"] == 4

    def test_write_failure_warns_and_returns_none(self, tmp_path):
        # A file where the directory should be: mkdir/write must fail.
        blocked = tmp_path / "blocker"
        blocked.write_text("not a directory")
        warnings: list[str] = []
        assert log_run(blocked, kind="run", experiment_id="e1",
                       log=warnings.append) is None
        assert warnings and "could not write" in warnings[0]


class TestReadRuns:
    def test_missing_file_is_empty(self, tmp_path):
        assert read_runs(tmp_path) == []

    def test_malformed_json_is_empty_not_an_error(self, tmp_path):
        """A hand-edited file must not crash the next run."""
        (tmp_path / RUN_LOG_NAME).write_text("{not json")
        assert read_runs(tmp_path) == []

    def test_a_bare_list_is_accepted(self, tmp_path):
        (tmp_path / RUN_LOG_NAME).write_text('[{"experiment_id": "e1"}]')
        assert read_runs(tmp_path) == [{"experiment_id": "e1"}]

    def test_appending_to_a_malformed_file_does_not_lose_the_new_record(self, tmp_path):
        (tmp_path / RUN_LOG_NAME).write_text("garbage")
        log_run(tmp_path, kind="run", experiment_id="e1")
        assert [r["experiment_id"] for r in read_runs(tmp_path)] == ["e1"]


class TestFormatRuns:
    def test_empty_log_says_so(self):
        assert "No runs logged yet" in format_runs([])

    def test_table_shows_the_experiment_id_and_split(self, tmp_path):
        log_run(tmp_path, kind="split", experiment_id="exp-abc",
                dataset="hr-case-train", split="p2/4", rows=77,
                scores={"hr_case_outcome": [1.0, 0.0]})
        out = format_runs(read_runs(tmp_path))
        for needle in ("exp-abc", "p2/4", "hr-case-train", "0.500", "n=2"):
            assert needle in out, needle

    def test_limit_keeps_the_most_recent(self, tmp_path):
        for i in range(5):
            log_run(tmp_path, kind="run", experiment_id=f"e{i}")
        out = format_runs(read_runs(tmp_path), limit=2)
        assert "e4" in out and "e3" in out and "e0" not in out

    def test_missing_scores_render_without_crashing(self, tmp_path):
        log_run(tmp_path, kind="run", experiment_id="e1")
        assert "e1" in format_runs(read_runs(tmp_path))
