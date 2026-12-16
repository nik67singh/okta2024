"""Unit tests for report publisher upload flexibility."""

from pathlib import Path
from unittest.mock import patch

from tdi_ai_testing.utils import report_publisher


def _mk_file(tmp_path: Path, name: str = "sample.json") -> str:
    p = tmp_path / name
    p.write_text('{"ok":true}', encoding="utf-8")
    return str(p)


@patch("tdi_ai_testing.utils.report_publisher.S3Helper")
def test_upload_file_to_s3_uses_defaults(mock_s3_cls, tmp_path, monkeypatch):
    file_path = _mk_file(tmp_path, "default-report.json")
    mock_s3 = mock_s3_cls.return_value
    mock_s3.upload_file.return_value = True

    monkeypatch.setenv("REPORTS_S3_BUCKET", "bucket-default")
    monkeypatch.setenv("REPORTS_S3_PREFIX", "test-reports")

    key = report_publisher.upload_file_to_s3(file_path, category="manual")

    assert key is not None
    args = mock_s3.upload_file.call_args.kwargs
    assert args["bucket_name"] == "bucket-default"
    assert args["object_key"].startswith("test-reports/manual/")
    assert args["object_key"].endswith("default-report.json")


@patch("tdi_ai_testing.utils.report_publisher.S3Helper")
def test_upload_file_to_s3_allows_bucket_and_prefix_override(mock_s3_cls, tmp_path):
    file_path = _mk_file(tmp_path, "override-report.json")
    mock_s3 = mock_s3_cls.return_value
    mock_s3.upload_file.return_value = True

    key = report_publisher.upload_file_to_s3(
        file_path,
        category="manual",
        bucket_name="my-s3-bucket",
        prefix="reports/test-agent1",
    )

    assert key == "reports/test-agent1/override-report.json"
    args = mock_s3.upload_file.call_args.kwargs
    assert args["bucket_name"] == "my-s3-bucket"
    assert args["object_key"] == "reports/test-agent1/override-report.json"


@patch("tdi_ai_testing.utils.report_publisher.S3Helper")
def test_upload_file_to_s3_allows_explicit_object_key_override(mock_s3_cls, tmp_path):
    file_path = _mk_file(tmp_path, "ignored-name.json")
    mock_s3 = mock_s3_cls.return_value
    mock_s3.upload_file.return_value = True

    key = report_publisher.upload_file_to_s3(
        file_path,
        category="manual",
        bucket_name="my-s3-bucket",
        prefix="reports/will-be-ignored",
        object_key="reports/test-agent1/performance-report-5PMToday.json",
    )

    assert key == "reports/test-agent1/performance-report-5PMToday.json"
    args = mock_s3.upload_file.call_args.kwargs
    assert args["bucket_name"] == "my-s3-bucket"
    assert args["object_key"] == "reports/test-agent1/performance-report-5PMToday.json"


@patch("tdi_ai_testing.utils.report_publisher.S3Helper")
def test_upload_file_to_s3_with_result_returns_placeholder(mock_s3_cls, tmp_path):
    file_path = _mk_file(tmp_path, "result-report.json")
    mock_s3 = mock_s3_cls.return_value
    mock_s3.upload_file.return_value = True

    result = report_publisher.upload_file_to_s3_with_result(
        file_path,
        category="manual",
        bucket_name="my-s3-bucket",
        prefix="reports/test-agent1",
    )

    assert result["success"] is True
    assert result["bucket"] == "my-s3-bucket"
    assert result["object_key"] == "reports/test-agent1/result-report.json"
    assert result["s3_uri"] == "s3://my-s3-bucket/reports/test-agent1/result-report.json"
    assert "TODO: generate CloudFront/signed access URL" in result["access_url_placeholder"]


@patch("tdi_ai_testing.utils.report_publisher.S3Helper")
def test_upload_file_to_s3_sets_inline_html_headers(mock_s3_cls, tmp_path, monkeypatch):
    file_path = _mk_file(tmp_path, "report.html")
    mock_s3 = mock_s3_cls.return_value
    mock_s3.upload_file.return_value = True

    monkeypatch.setenv("REPORTS_S3_BUCKET", "bucket-default")
    monkeypatch.setenv("REPORTS_S3_PREFIX", "test-reports")

    key = report_publisher.upload_file_to_s3(file_path, category="manual")

    assert key is not None
    args = mock_s3.upload_file.call_args.kwargs
    assert args["extra_args"]["ContentType"] == "text/html; charset=utf-8"
    assert args["extra_args"]["ContentDisposition"] == 'inline; filename="report.html"'


@patch("tdi_ai_testing.utils.report_publisher.S3Helper")
def test_upload_file_to_s3_sets_inline_json_headers(mock_s3_cls, tmp_path, monkeypatch):
    file_path = _mk_file(tmp_path, "report.json")
    mock_s3 = mock_s3_cls.return_value
    mock_s3.upload_file.return_value = True

    monkeypatch.setenv("REPORTS_S3_BUCKET", "bucket-default")
    monkeypatch.setenv("REPORTS_S3_PREFIX", "test-reports")

    key = report_publisher.upload_file_to_s3(file_path, category="manual")

    assert key is not None
    args = mock_s3.upload_file.call_args.kwargs
    assert args["extra_args"]["ContentType"] == "application/json; charset=utf-8"
    assert args["extra_args"]["ContentDisposition"] == 'inline; filename="report.json"'
