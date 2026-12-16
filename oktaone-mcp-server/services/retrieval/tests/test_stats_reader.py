"""Tests for src/utils/stats_reader.StatsWriter — reads pre-computed connector
ingestion statistics from S3 (written by the separate rag-connectors pipeline).

Business scenarios covered:
  1. read() returns the parsed stats dict for a single connector on success.
  2. read() returns None (not raise) on any S3/parse error, so a missing or
     corrupt stats file never breaks the caller (e.g. an admin stats page).
  3. read_all() aggregates stats across paginated S3 listings, keyed by the
     "source_system" field found *inside* each stats document (not the S3 key).
  4. read_all() skips non-.json keys in the _stats_/ prefix.
  5. A single connector's stats file failing to parse is logged and skipped
     without aborting the aggregation of the other connectors' stats.
  6. A top-level failure (e.g. listing the bucket fails) returns {} rather
     than raising.
"""
import json
from unittest.mock import MagicMock, patch

from src.utils.stats_reader import StatsWriter


# ---------------------------------------------------------------------------
# 1 & 2. read()
# ---------------------------------------------------------------------------

class TestRead:
    def test_read_success_returns_parsed_stats(self):
        mock_s3 = MagicMock()
        mock_body = MagicMock()
        mock_body.read.return_value = json.dumps({"source_system": "servicenow", "doc_count": 42}).encode()
        mock_s3.get_object.return_value = {"Body": mock_body}

        with patch("src.utils.stats_reader.boto3.client", return_value=mock_s3):
            result = StatsWriter.read("servicenow")

        assert result == {"source_system": "servicenow", "doc_count": 42}
        mock_s3.get_object.assert_called_once()
        _, kwargs = mock_s3.get_object.call_args
        assert kwargs["Key"] == "_stats_/servicenow.json"

    def test_read_exception_returns_none(self):
        mock_s3 = MagicMock()
        mock_s3.get_object.side_effect = Exception("NoSuchKey")

        with patch("src.utils.stats_reader.boto3.client", return_value=mock_s3):
            result = StatsWriter.read("servicenow")

        assert result is None


# ---------------------------------------------------------------------------
# 3, 4, 5. read_all()
# ---------------------------------------------------------------------------

class TestReadAll:
    def _s3_with_page(self, contents):
        mock_s3 = MagicMock()
        mock_paginator = MagicMock()
        mock_paginator.paginate.return_value = [{"Contents": contents}]
        mock_s3.get_paginator.return_value = mock_paginator
        return mock_s3

    def _obj(self, source_system, doc_count):
        body = MagicMock()
        body.read.return_value = json.dumps(
            {"source_system": source_system, "doc_count": doc_count}
        ).encode()
        return {"Body": body}

    def test_read_all_aggregates_by_source_system_field(self):
        mock_s3 = self._s3_with_page([
            {"Key": "_stats_/servicenow.json"},
            {"Key": "_stats_/workday.json"},
        ])
        mock_s3.get_object.side_effect = [
            self._obj("servicenow", 10),
            self._obj("workday", 20),
        ]

        with patch("src.utils.stats_reader.boto3.client", return_value=mock_s3):
            result = StatsWriter.read_all()

        assert result == {
            "servicenow": {"source_system": "servicenow", "doc_count": 10},
            "workday": {"source_system": "workday", "doc_count": 20},
        }

    def test_read_all_skips_non_json_keys(self):
        mock_s3 = self._s3_with_page([
            {"Key": "_stats_/README.md"},
            {"Key": "_stats_/workday.json"},
        ])
        mock_s3.get_object.return_value = self._obj("workday", 5)

        with patch("src.utils.stats_reader.boto3.client", return_value=mock_s3):
            result = StatsWriter.read_all()

        assert result == {"workday": {"source_system": "workday", "doc_count": 5}}
        mock_s3.get_object.assert_called_once()

    def test_read_all_per_object_failure_is_skipped_not_fatal(self):
        mock_s3 = self._s3_with_page([
            {"Key": "_stats_/broken.json"},
            {"Key": "_stats_/workday.json"},
        ])
        mock_s3.get_object.side_effect = [
            Exception("corrupt object"),
            self._obj("workday", 7),
        ]

        with patch("src.utils.stats_reader.boto3.client", return_value=mock_s3):
            result = StatsWriter.read_all()

        assert result == {"workday": {"source_system": "workday", "doc_count": 7}}

    def test_read_all_skips_object_missing_source_system_field(self):
        mock_s3 = self._s3_with_page([{"Key": "_stats_/nosource.json"}])
        body = MagicMock()
        body.read.return_value = json.dumps({"doc_count": 1}).encode()
        mock_s3.get_object.return_value = {"Body": body}

        with patch("src.utils.stats_reader.boto3.client", return_value=mock_s3):
            result = StatsWriter.read_all()

        assert result == {}

    def test_read_all_top_level_failure_returns_empty_dict(self):
        mock_s3 = MagicMock()
        mock_s3.get_paginator.side_effect = Exception("bucket unreachable")

        with patch("src.utils.stats_reader.boto3.client", return_value=mock_s3):
            result = StatsWriter.read_all()

        assert result == {}
