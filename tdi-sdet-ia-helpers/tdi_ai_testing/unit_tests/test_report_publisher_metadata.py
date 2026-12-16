"""The S3 metadata upload_file_to_s3 records: the GitHub Actions run and job a
report came from, so the TDI DevProd portal can find that job's CI log.

S3 is replaced with a fake that records the upload, so no AWS access is needed.
"""

import pytest

from tdi_ai_testing.utils import report_publisher

GITHUB_ENV = {
    "GITHUB_REPOSITORY": "atko-bt/tdi-regression-tests-ai-agents",
    "GITHUB_RUN_ID": "18234567890",
    "GITHUB_RUN_ATTEMPT": "2",
    "GITHUB_SHA": "0123456789abcdef0123456789abcdef01234567",
    "GITHUB_JOB": "ui-tests",
}


@pytest.fixture
def uploads(monkeypatch, tmp_path):
    """Calls to S3Helper.upload_file, plus a report file to upload."""
    calls = []

    class FakeS3Helper:
        def upload_file(self, **kwargs):
            calls.append(kwargs)
            return True

    monkeypatch.setattr(report_publisher, "S3Helper", FakeS3Helper)
    monkeypatch.setenv("REPORTS_S3_UPLOAD", "true")
    for var in GITHUB_ENV:
        monkeypatch.delenv(var, raising=False)
    report = tmp_path / "report.html"
    report.write_text("<html></html>")
    return calls, str(report)


def test_ci_upload_records_the_github_run_and_job(uploads, monkeypatch):
    calls, report = uploads
    for var, value in GITHUB_ENV.items():
        monkeypatch.setenv(var, value)
    report_publisher.upload_file_to_s3(report, category="ui_test", object_key="p/e/ui_test/r1/report.html")
    metadata = calls[0]["metadata"]
    assert {k: metadata[k] for k in report_publisher._GITHUB_METADATA} == {
        "github_repository": "atko-bt/tdi-regression-tests-ai-agents",
        "github_run_id": "18234567890",
        "github_run_attempt": "2",
        "github_sha": "0123456789abcdef0123456789abcdef01234567",
        "github_job": "ui-tests",
    }
    # The existing fields are still there.
    assert metadata["source"] == "tdi-sdet-ia" and metadata["category"] == "ui_test" and metadata["generated_at_utc"]


def test_local_upload_records_no_github_fields(uploads):
    calls, report = uploads
    report_publisher.upload_file_to_s3(report, object_key="p/e/t/r1/report.html")
    assert not any(key.startswith("github_") for key in calls[0]["metadata"])


def test_a_partly_set_environment_records_only_what_is_set(uploads, monkeypatch):
    calls, report = uploads
    monkeypatch.setenv("GITHUB_RUN_ID", "1")
    monkeypatch.setenv("GITHUB_JOB", "")
    report_publisher.upload_file_to_s3(report, object_key="p/e/t/r1/report.html")
    assert [k for k in calls[0]["metadata"] if k.startswith("github_")] == ["github_run_id"]


def test_callers_metadata_still_wins(uploads, monkeypatch):
    calls, report = uploads
    monkeypatch.setenv("GITHUB_RUN_ID", "1")
    report_publisher.upload_file_to_s3(report, object_key="p/e/t/r1/report.html", metadata={"github_run_id": "2"})
    assert calls[0]["metadata"]["github_run_id"] == "2"
