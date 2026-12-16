"""
Unit tests for tdi_ai_testing.aws.s3_helper.S3Helper.

All AWS calls are mocked — no real credentials or network access required.
"""

import os
import pytest
from unittest.mock import MagicMock, patch
from botocore.exceptions import ClientError

from tdi_ai_testing.aws.s3_helper import S3Helper


# ── Helpers ──────────────────────────────────────────────────────────────

REGION = "us-west-2"
BUCKET = "my-test-bucket"
KEY = "reports/2026/output.csv"


def _make_client_error(code: int, message: str = "Error") -> ClientError:
    """Build a botocore ClientError with the given HTTP status code."""
    return ClientError(
        {"Error": {"Code": str(code), "Message": message}},
        "HeadObject",
    )


@pytest.fixture()
def helper():
    """Return an S3Helper whose internal S3 client is a MagicMock."""
    with patch("tdi_ai_testing.aws.s3_helper.boto3.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_client = MagicMock()
        mock_session.client.return_value = mock_client

        bucket = S3Helper(overrides={"Region": REGION})
        # Expose the mock for assertions inside tests
        bucket._mock_client = mock_client
        yield bucket


# ── Upload tests ─────────────────────────────────────────────────────────

class TestUploadFile:
    def test_upload_success(self, helper, tmp_path):
        """upload_file returns True and calls upload_file on the S3 client."""
        local_file = tmp_path / "data.txt"
        local_file.write_text("hello")

        result = helper.upload_file(BUCKET, KEY, str(local_file))

        assert result is True
        helper._mock_client.upload_file.assert_called_once()
        call_kwargs = helper._mock_client.upload_file.call_args
        assert call_kwargs.kwargs["Bucket"] == BUCKET
        assert call_kwargs.kwargs["Key"] == KEY

    def test_upload_with_metadata(self, helper, tmp_path):
        """Custom metadata is forwarded via ExtraArgs."""
        local_file = tmp_path / "data.txt"
        local_file.write_text("hello")
        meta = {"x-amz-meta-myVal": "test"}

        result = helper.upload_file(BUCKET, KEY, str(local_file), metadata=meta)

        assert result is True
        call_kwargs = helper._mock_client.upload_file.call_args
        assert call_kwargs.kwargs["ExtraArgs"]["Metadata"] == meta

    def test_upload_different_buckets(self, helper, tmp_path):
        """Different callers can target different buckets."""
        local_file = tmp_path / "data.txt"
        local_file.write_text("hello")

        helper.upload_file("bucket-A", KEY, str(local_file))
        helper.upload_file("bucket-B", KEY, str(local_file))

        calls = helper._mock_client.upload_file.call_args_list
        assert calls[0].kwargs["Bucket"] == "bucket-A"
        assert calls[1].kwargs["Bucket"] == "bucket-B"

    def test_upload_failure_returns_false(self, helper, tmp_path):
        """On ClientError the method returns False instead of raising."""
        local_file = tmp_path / "data.txt"
        local_file.write_text("hello")
        helper._mock_client.upload_file.side_effect = _make_client_error(403, "Forbidden")

        result = helper.upload_file(BUCKET, KEY, str(local_file))

        assert result is False


# ── Download (fetch) tests ───────────────────────────────────────────────

class TestDownloadFile:
    def test_download_success(self, helper, tmp_path):
        """download_file returns True and calls download_file on the client."""
        dest = str(tmp_path / "downloaded.txt")

        result = helper.download_file(BUCKET, KEY, dest)

        assert result is True
        helper._mock_client.download_file.assert_called_once_with(
            Bucket=BUCKET,
            Key=KEY,
            Filename=dest,
        )

    def test_download_failure_returns_false(self, helper, tmp_path):
        """On ClientError the method returns False."""
        dest = str(tmp_path / "downloaded.txt")
        helper._mock_client.download_file.side_effect = _make_client_error(404, "Not Found")

        result = helper.download_file(BUCKET, KEY, dest)

        assert result is False


# ── Existence-check tests ────────────────────────────────────────────────

class TestCheckFileExists:
    def test_exists_returns_true(self, helper):
        """head_object succeeds → True."""
        helper._mock_client.head_object.return_value = {}
        assert helper.check_file_exists(BUCKET, KEY) is True

    def test_not_found_returns_false(self, helper):
        """404 from head_object → False."""
        helper._mock_client.head_object.side_effect = _make_client_error(404)
        assert helper.check_file_exists(BUCKET, KEY) is False

    def test_other_error_raises(self, helper):
        """Non-404 errors propagate as exceptions."""
        helper._mock_client.head_object.side_effect = _make_client_error(500, "Internal")
        with pytest.raises(ClientError):
            helper.check_file_exists(BUCKET, KEY)


# ── Delete tests ─────────────────────────────────────────────────────────

class TestDeleteFile:
    def test_delete_success(self, helper):
        """delete_file returns True on success."""
        assert helper.delete_file(BUCKET, KEY) is True
        helper._mock_client.delete_object.assert_called_once_with(Bucket=BUCKET, Key=KEY)

    def test_delete_failure_returns_false(self, helper):
        """On ClientError the method returns False."""
        helper._mock_client.delete_object.side_effect = _make_client_error(403, "Forbidden")
        assert helper.delete_file(BUCKET, KEY) is False


# ── Credential resolution tests ──────────────────────────────────────────

class TestCredentialResolution:
    @patch.dict(os.environ, {"AwsSSOProfileName": "my-sso-profile", "Region": "us-east-1"}, clear=False)
    def test_profile_from_env(self):
        """When AwsSSOProfileName is set, it is picked up automatically."""
        with patch("tdi_ai_testing.aws.s3_helper.boto3.Session") as mock_session_cls:
            mock_session_cls.return_value = MagicMock()
            S3Helper()

            mock_session_cls.assert_called_once_with(
                profile_name="my-sso-profile",
                region_name="us-east-1",
            )

    def test_overrides_take_precedence(self):
        """Overrides dict wins over env vars."""
        with patch("tdi_ai_testing.aws.s3_helper.boto3.Session") as mock_session_cls:
            mock_session_cls.return_value = MagicMock()
            S3Helper(overrides={
                "Region": "eu-west-1",
                "AwsSSOProfileName": "explicit-profile",
            })

            mock_session_cls.assert_called_once_with(
                profile_name="explicit-profile",
                region_name="eu-west-1",
            )

    @patch("tdi_ai_testing.aws.s3_helper.load_dotenv")
    @patch.dict(os.environ, {}, clear=True)
    def test_default_credentials_when_no_profile(self, _mock_dotenv):
        """Without a profile the default credential chain is used."""
        with patch("tdi_ai_testing.aws.s3_helper.boto3.Session") as mock_session_cls:
            mock_session_cls.return_value = MagicMock()
            S3Helper(overrides={"Region": REGION})

            mock_session_cls.assert_called_once_with(region_name=REGION)
