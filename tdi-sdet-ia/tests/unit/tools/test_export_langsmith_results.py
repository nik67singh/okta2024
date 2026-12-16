"""
Unit tests for tdi_ai_testing.tools.export_langsmith_results.

All LangSmith SDK and S3 upload calls are mocked — no real credentials,
network access, or running services required.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from tdi_ai_testing.tools.export_langsmith_results import (
    _build_filter_query,
    _fetch_runs,
    _parse_date,
    _runs_to_csv,
    _runs_to_json,
    _serialize_run,
    _upload_to_s3,
    _write_output,
    build_parser,
    main,
)


# ── Fixtures & helpers ────────────────────────────────────────────────────────


def _fake_sdk_run(
    run_id: str = "run-1",
    name: str = "test_run",
    status: str = "success",
    start_time: str = "2026-01-15T10:00:00",
    end_time: str = "2026-01-15T10:01:00",
) -> MagicMock:
    """Build an SDK-like run with concrete cursor attributes and .dict()."""
    run = MagicMock(spec=["id", "start_time", "dict"])
    run.id = run_id
    run.start_time = datetime.fromisoformat(start_time)
    run.dict.return_value = {
        "id": run_id,
        "name": name,
        "status": status,
        "start_time": start_time,
        "end_time": end_time,
        "error": None,
        "inputs": {},
        "outputs": {},
    }
    return run


def _fake_run(
    run_id: str = "run-1",
    name: str = "test_run",
    status: str = "success",
    start_time: str = "2026-01-15T10:00:00",
    end_time: str = "2026-01-15T10:01:00",
) -> dict:
    """Plain dict matching what _serialize_run returns from a mock SDK run."""
    return {
        "id": run_id,
        "name": name,
        "status": status,
        "start_time": start_time,
        "end_time": end_time,
        "error": None,
        "inputs": {},
        "outputs": {},
    }


@pytest.fixture()
def mock_langsmith_client():
    """Patch _build_client so no real SDK connection is made."""
    with patch(
        "tdi_ai_testing.tools.export_langsmith_results._build_client"
    ) as mock_build:
        sdk_client = MagicMock()
        mock_build.return_value = sdk_client
        yield sdk_client


# ── _parse_date ───────────────────────────────────────────────────────────────


class TestParseDate:
    def test_parses_valid_date(self):
        dt = _parse_date("2026-01-15")
        assert dt.year == 2026
        assert dt.month == 1
        assert dt.day == 15
        assert dt.tzinfo == timezone.utc

    def test_parses_iso_datetime_with_z(self):
        dt = _parse_date("2026-01-15T10:30:00Z")
        assert dt.year == 2026
        assert dt.hour == 10
        assert dt.minute == 30
        assert dt.tzinfo == timezone.utc

    def test_parses_iso_datetime_without_z(self):
        dt = _parse_date("2026-01-15T10:30:00")
        assert dt.hour == 10
        assert dt.tzinfo == timezone.utc

    def test_end_of_day_ignored_for_datetime(self):
        dt = _parse_date("2026-01-15T10:30:00Z", end_of_day=True)
        assert dt.hour == 10  # not overridden to 23

    def test_end_of_day_sets_time(self):
        dt = _parse_date("2026-01-15", end_of_day=True)
        assert dt.hour == 23
        assert dt.minute == 59
        assert dt.second == 59

    def test_raises_on_invalid_format(self):
        with pytest.raises(ValueError, match="Invalid date"):
            _parse_date("15-01-2026")

    def test_raises_on_garbage_input(self):
        with pytest.raises(ValueError, match="Invalid date"):
            _parse_date("not-a-date")


# ── _build_filter_query ───────────────────────────────────────────────────────


class TestBuildFilterQuery:
    def test_returns_none_when_no_run_name(self):
        assert _build_filter_query(None) is None

    def test_returns_eq_filter_for_run_name(self):
        result = _build_filter_query("my-eval-run")
        assert result == 'eq(name, "my-eval-run")'


# ── _fetch_runs ───────────────────────────────────────────────────────────────


class TestFetchRuns:
    def test_partial_page_deduplicates_ids_not_timestamps(self, mock_langsmith_client):
        mock_langsmith_client.list_runs.side_effect = [iter([
            _fake_sdk_run(run_id="r1", name="first"),
            _fake_sdk_run(run_id="r1", name="duplicate"),
            _fake_sdk_run(run_id="r2", name="same-timestamp"),
        ])]

        runs = _fetch_runs(
            mock_langsmith_client, project="p", filter_query=None,
            limit=0, start_time=None, end_time=None,
        )

        assert [run["id"] for run in runs] == ["r1", "r2"]
        assert [run["name"] for run in runs] == ["first", "same-timestamp"]
        mock_langsmith_client.list_runs.assert_called_once_with(project_name="p", limit=100)

    @pytest.mark.parametrize("limit", [0, None, 102])
    def test_pagination_preserves_filters_and_caps_unique_runs(self, mock_langsmith_client, limit):
        # SDK timestamps can be naive; the next cursor must still be UTC-aware.
        newest = datetime(2026, 1, 15, 10)
        first_page = [
            _fake_sdk_run(
                run_id=f"run-{index}",
                start_time=(newest - timedelta(seconds=index)).isoformat(),
            )
            for index in range(100)
        ]
        boundary = first_page[-1].start_time
        second_page = [
            _fake_sdk_run(
                run_id="run-99", name="duplicate-boundary", start_time=boundary.isoformat(),
            ),
            _fake_sdk_run(run_id="run-100", start_time=boundary.isoformat()),
            _fake_sdk_run(run_id="run-101", start_time=(boundary - timedelta(seconds=1)).isoformat()),
            _fake_sdk_run(run_id="run-102", start_time=(boundary - timedelta(seconds=2)).isoformat()),
        ]
        mock_langsmith_client.list_runs.side_effect = [iter(first_page), iter(second_page)]
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        end = datetime(2026, 1, 31, tzinfo=timezone.utc)
        filter_query = 'eq(name, "my-run")'

        runs = _fetch_runs(
            mock_langsmith_client, project="p", filter_query=filter_query,
            limit=limit, start_time=start, end_time=end,
        )

        expected_count = limit or 103
        assert [run["id"] for run in runs] == [f"run-{index}" for index in range(expected_count)]
        assert runs[99]["name"] == "test_run"
        assert mock_langsmith_client.list_runs.call_args_list == [
            call(project_name="p", limit=100, filter=filter_query, start_time=start, end_time=end),
            call(
                project_name="p", limit=100, filter=filter_query, start_time=start,
                end_time=boundary.replace(tzinfo=timezone.utc),
            ),
        ]

    def test_limit_at_full_page_boundary_does_not_fetch_again(self, mock_langsmith_client):
        page = [_fake_sdk_run(run_id=f"run-{index}") for index in range(100)]
        mock_langsmith_client.list_runs.side_effect = [iter(page)]

        runs = _fetch_runs(
            mock_langsmith_client, project="p", filter_query=None,
            limit=100, start_time=None, end_time=None,
        )

        assert [run["id"] for run in runs] == [f"run-{index}" for index in range(100)]
        mock_langsmith_client.list_runs.assert_called_once_with(project_name="p", limit=100)

    @pytest.mark.parametrize("repeat_page", [False, True], ids=["empty-page", "no-cursor-progress"])
    def test_pagination_stops_after_empty_or_repeated_page(self, mock_langsmith_client, repeat_page):
        page = [_fake_sdk_run(run_id=f"run-{index}") for index in range(100)]
        mock_langsmith_client.list_runs.side_effect = [iter(page), iter(page if repeat_page else [])]

        runs = _fetch_runs(
            mock_langsmith_client, project="p", filter_query=None,
            limit=0, start_time=None, end_time=None,
        )

        assert [run["id"] for run in runs] == [f"run-{index}" for index in range(100)]
        assert mock_langsmith_client.list_runs.call_args_list == [
            call(project_name="p", limit=100),
            call(project_name="p", limit=100, end_time=page[-1].start_time.replace(tzinfo=timezone.utc)),
        ]

    def test_stops_when_oldest_run_reaches_start_time(self, mock_langsmith_client):
        start = datetime(2026, 1, 15, 10, tzinfo=timezone.utc)
        page = [
            _fake_sdk_run(run_id=f"run-{index}", start_time=start.isoformat())
            for index in range(100)
        ]
        mock_langsmith_client.list_runs.side_effect = [iter(page)]

        runs = _fetch_runs(
            mock_langsmith_client, project="p", filter_query=None,
            limit=0, start_time=start, end_time=None,
        )

        assert [run["id"] for run in runs] == [f"run-{index}" for index in range(100)]
        mock_langsmith_client.list_runs.assert_called_once_with(project_name="p", limit=100, start_time=start)


# ── _serialize_run ────────────────────────────────────────────────────────────


class TestSerializeRun:
    def test_uses_dict_method(self):
        run = MagicMock()
        run.dict.return_value = {"id": "x", "name": "y"}
        del run.model_dump
        assert _serialize_run(run) == {"id": "x", "name": "y"}

    def test_uses_model_dump_fallback(self):
        run = MagicMock(spec=["model_dump"])
        run.model_dump.return_value = {"id": "pydantic-v2"}
        assert _serialize_run(run)["id"] == "pydantic-v2"

    def test_attribute_fallback(self):
        class BareRun:
            id = "bare-id"
            name = "bare-name"
            status = "success"
            start_time = "2026-01-01"
            end_time = "2026-01-02"
            inputs = {}
            outputs = {}
            error = None

        result = _serialize_run(BareRun())
        assert result["id"] == "bare-id"
        assert result["name"] == "bare-name"


# ── _runs_to_csv ──────────────────────────────────────────────────────────────


class TestRunsToCsv:
    def test_produces_valid_csv(self):
        runs = [_fake_run(run_id="r1"), _fake_run(run_id="r2")]
        content = _runs_to_csv(runs)
        reader = list(csv.DictReader(io.StringIO(content)))
        assert len(reader) == 2
        assert reader[0]["id"] == "r1"
        assert reader[1]["id"] == "r2"

    def test_header_contains_expected_columns(self):
        content = _runs_to_csv([])
        first_line = content.splitlines()[0]
        assert "id" in first_line
        assert "name" in first_line
        assert "status" in first_line
        assert "start_time" in first_line
        assert "end_time" in first_line

    def test_empty_runs_produces_header_only(self):
        content = _runs_to_csv([])
        lines = [l for l in content.splitlines() if l]
        assert len(lines) == 1  # header only

    def test_extra_keys_in_run_are_ignored(self):
        runs = [{"id": "r1", "name": "n", "status": "ok", "unexpected_key": "ignored",
                 "start_time": "", "end_time": "", "error": None}]
        content = _runs_to_csv(runs)
        assert "unexpected_key" not in content


# ── _runs_to_json ─────────────────────────────────────────────────────────────


class TestRunsToJson:
    def test_produces_valid_json(self):
        runs = [_fake_run()]
        content = _runs_to_json(runs, "my-project", None, None, None)
        data = json.loads(content)
        assert data["run_count"] == 1
        assert len(data["runs"]) == 1

    def test_contains_metadata_wrapper(self):
        content = _runs_to_json([], "p", "run-x", "2026-01-01", "2026-01-31")
        data = json.loads(content)
        assert data["project"] == "p"
        assert data["filters"]["run_name"] == "run-x"
        assert data["filters"]["start_date"] == "2026-01-01"
        assert data["filters"]["end_date"] == "2026-01-31"
        assert "exported_at" in data

    def test_empty_runs(self):
        data = json.loads(_runs_to_json([], "proj", None, None, None))
        assert data["run_count"] == 0
        assert data["runs"] == []


# ── _write_output ─────────────────────────────────────────────────────────────


class TestWriteOutput:
    def test_creates_file(self, tmp_path):
        out = tmp_path / "out.json"
        assert _write_output('{"x": 1}', out) is True
        assert out.exists()
        assert out.read_text() == '{"x": 1}'

    def test_creates_parent_dirs(self, tmp_path):
        out = tmp_path / "deep" / "nested" / "out.csv"
        assert _write_output("header\n", out) is True
        assert out.exists()

    def test_returns_false_on_error(self, tmp_path):
        out = tmp_path / "out.json"
        with patch.object(Path, "write_text", side_effect=OSError("no space")):
            assert _write_output("data", out) is False


# ── _upload_to_s3 ─────────────────────────────────────────────────────────────


class TestUploadToS3:
    def test_returns_true_on_success(self, tmp_path):
        fake_file = tmp_path / "out.json"
        fake_file.write_text("{}")
        with patch(
            "tdi_ai_testing.tools.export_langsmith_results.upload_file_to_s3_with_result"
        ) as mock_upload:
            mock_upload.return_value = {"success": True, "object_key": "langsmith/out.json"}
            result = _upload_to_s3(str(fake_file), "my-bucket", "langsmith")

        assert result is True
        mock_upload.assert_called_once()

    def test_returns_false_on_failure(self, tmp_path):
        with patch(
            "tdi_ai_testing.tools.export_langsmith_results.upload_file_to_s3_with_result"
        ) as mock_upload:
            mock_upload.return_value = {"success": False, "error": "Access denied"}
            result = _upload_to_s3("file.json", "bucket", None)

        assert result is False

    def test_returns_false_on_exception(self):
        with patch(
            "tdi_ai_testing.tools.export_langsmith_results.upload_file_to_s3_with_result",
            side_effect=RuntimeError("network error"),
        ):
            result = _upload_to_s3("file.json", "bucket", None)

        assert result is False


# ── main() integration ────────────────────────────────────────────────────────


class TestMain:
    def _run(self, argv: list[str]) -> int:
        with patch.object(sys, "argv", ["export_langsmith_results.py"] + argv):
            return main()

    def test_json_output_success(self, mock_langsmith_client, tmp_path):
        """Happy path — JSON export."""
        mock_langsmith_client.list_runs.return_value = iter([_fake_sdk_run()])
        out = str(tmp_path / "out.json")

        rc = self._run(["--project", "my-project", "--output-format", "json", "--output", out])

        assert rc == 0
        assert Path(out).exists()
        data = json.loads(Path(out).read_text())
        assert data["run_count"] == 1

    def test_csv_output_success(self, mock_langsmith_client, tmp_path):
        """Happy path — CSV export."""
        mock_langsmith_client.list_runs.return_value = iter([_fake_sdk_run()])
        out = str(tmp_path / "out.csv")

        rc = self._run(["--project", "my-project", "--output-format", "csv", "--output", out])

        assert rc == 0
        assert Path(out).exists()

    def test_run_name_filter_forwarded(self, mock_langsmith_client, tmp_path):
        """--run-name becomes a LangSmith eq() filter."""
        mock_langsmith_client.list_runs.return_value = iter([])
        out = str(tmp_path / "out.json")

        self._run(["--project", "p", "--run-name", "my-run", "--output", out])

        call_kwargs = mock_langsmith_client.list_runs.call_args.kwargs
        assert call_kwargs["filter"] == 'eq(name, "my-run")'

    def test_date_filters_forwarded(self, mock_langsmith_client, tmp_path):
        """--start-date and --end-date are parsed and forwarded to list_runs."""
        mock_langsmith_client.list_runs.return_value = iter([])
        out = str(tmp_path / "out.json")

        self._run([
            "--project", "p",
            "--start-date", "2026-01-01",
            "--end-date", "2026-01-31",
            "--output", out,
        ])

        call_kwargs = mock_langsmith_client.list_runs.call_args.kwargs
        assert call_kwargs["start_time"] == datetime(2026, 1, 1, tzinfo=timezone.utc)
        assert call_kwargs["end_time"].day == 31

    def test_no_filter_when_no_run_name(self, mock_langsmith_client, tmp_path):
        """filter kwarg is absent when --run-name is omitted."""
        mock_langsmith_client.list_runs.return_value = iter([])
        out = str(tmp_path / "out.json")

        self._run(["--project", "p", "--output", out])

        call_kwargs = mock_langsmith_client.list_runs.call_args.kwargs
        assert "filter" not in call_kwargs

    def test_missing_s3_bucket_returns_error_code(self, mock_langsmith_client, tmp_path):
        """--upload-s3 without --s3-bucket exits with code 2."""
        mock_langsmith_client.list_runs.return_value = iter([])
        out = str(tmp_path / "out.json")

        rc = self._run(["--project", "p", "--upload-s3", "--output", out])

        assert rc == 2

    def test_s3_upload_triggered(self, mock_langsmith_client, tmp_path):
        """When --upload-s3 and --s3-bucket are given, S3 upload is called."""
        mock_langsmith_client.list_runs.return_value = iter([_fake_sdk_run()])
        out = str(tmp_path / "out.json")

        with patch(
            "tdi_ai_testing.tools.export_langsmith_results._upload_to_s3",
            return_value=True,
        ) as mock_s3:
            rc = self._run([
                "--project", "p",
                "--upload-s3", "--s3-bucket", "my-bucket",
                "--output", out,
            ])

        assert rc == 0
        mock_s3.assert_called_once_with(out, "my-bucket", None)

    def test_s3_upload_failure_returns_1(self, mock_langsmith_client, tmp_path):
        """S3 upload failure propagates as exit code 1."""
        mock_langsmith_client.list_runs.return_value = iter([])
        out = str(tmp_path / "out.json")

        with patch(
            "tdi_ai_testing.tools.export_langsmith_results._upload_to_s3",
            return_value=False,
        ):
            rc = self._run([
                "--project", "p",
                "--upload-s3", "--s3-bucket", "bad-bucket",
                "--output", out,
            ])

        assert rc == 1

    def test_invalid_start_date_returns_error_code(self, mock_langsmith_client, tmp_path):
        """Bad --start-date format returns exit code 2."""
        mock_langsmith_client.list_runs.return_value = iter([])
        out = str(tmp_path / "out.json")

        rc = self._run(["--project", "p", "--start-date", "01/01/2026", "--output", out])

        assert rc == 2

    def test_limit_forwarded(self, mock_langsmith_client, tmp_path):
        """--limit caps exported runs while SDK requests keep a page size of 100."""
        page = [_fake_sdk_run(run_id=f"run-{index}") for index in range(100)]
        mock_langsmith_client.list_runs.side_effect = [iter(page)]
        out = str(tmp_path / "out.json")

        rc = self._run(["--project", "p", "--limit", "25", "--output", out])

        assert rc == 0
        mock_langsmith_client.list_runs.assert_called_once_with(project_name="p", limit=100)
        data = json.loads(Path(out).read_text())
        assert data["run_count"] == 25
        assert [run["id"] for run in data["runs"]] == [f"run-{index}" for index in range(25)]

    def test_default_output_filename_uses_format(self, mock_langsmith_client, tmp_path, monkeypatch):
        """When --output is omitted, the default filename matches the format."""
        mock_langsmith_client.list_runs.return_value = iter([])
        monkeypatch.chdir(tmp_path)

        self._run(["--project", "p", "--output-format", "csv"])

        assert (tmp_path / "langsmith_export.csv").exists()
