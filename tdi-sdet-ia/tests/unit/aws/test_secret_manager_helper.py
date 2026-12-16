"""
Unit tests for tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper.

All AWS calls are mocked — no real credentials required.
"""

import json
import os
import pytest
from unittest.mock import MagicMock, patch

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper


@pytest.fixture()
def helper():
    """Return a SecretManagerHelper with a mocked Secrets Manager client."""
    with patch("tdi_ai_testing.aws.secret_manager_helper.boto3.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_client = MagicMock()
        mock_session.client.return_value = mock_client

        h = SecretManagerHelper(overrides={"Region": "us-west-2"})
        h._mock_client = mock_client
        yield h


class TestFetchSecrets:
    def test_fetch_returns_populated_dict(self, helper):
        """fetch_secrets returns a merged dictionary of all keys."""
        helper._mock_client.get_secret_value.return_value = {
            "SecretString": json.dumps({
                "LANGSMITH_API_KEY": "test-key-123",
                "DEPLOYMENT_API_URL": "https://example.com",
            })
        }

        result = helper.fetch_secrets(["my-secret"])

        assert isinstance(result, dict)
        assert result["LANGSMITH_API_KEY"] == "test-key-123"
        assert result["DEPLOYMENT_API_URL"] == "https://example.com"

    def test_fetch_keeps_unknown_keys(self, helper):
        """Unknown keys are preserved in dictionary mode."""
        helper._mock_client.get_secret_value.return_value = {
            "SecretString": json.dumps({
                "UNKNOWN_KEY": "value",
                "LANGSMITH_API_KEY": "abc",
            })
        }

        result = helper.fetch_secrets(["my-secret"])

        assert result["LANGSMITH_API_KEY"] == "abc"
        assert result["UNKNOWN_KEY"] == "value"

    def test_fetch_merges_multiple_containers(self, helper):
        """Multiple secret containers are merged into one dictionary."""
        helper._mock_client.get_secret_value.side_effect = [
            {"SecretString": json.dumps({"LANGSMITH_API_KEY": "key1"})},
            {"SecretString": json.dumps({"DEPLOYMENT_API_URL": "url2"})},
        ]

        result = helper.fetch_secrets(["secret-a", "secret-b"])

        assert result["LANGSMITH_API_KEY"] == "key1"
        assert result["DEPLOYMENT_API_URL"] == "url2"

    def test_fetch_returns_empty_when_no_locator(self, helper):
        """When no secret names or locator are provided, return empty dict."""
        with patch.dict(os.environ, {}, clear=True):
            helper.overrides = {}
            result = helper.fetch_secrets()
            assert result == {}

    def test_fetch_handles_invalid_json(self, helper):
        """Non-JSON secret values are skipped without crashing."""
        helper._mock_client.get_secret_value.return_value = {
            "SecretString": "not-json"
        }

        result = helper.fetch_secrets(["bad-secret"])
        assert result == {}

    def test_fetch_handles_api_error(self, helper):
        """AWS API errors are logged, not raised."""
        helper._mock_client.get_secret_value.side_effect = Exception("AccessDenied")

        result = helper.fetch_secrets(["locked-secret"])
        assert result == {}


class TestLoadSecretsToEnv:
    @patch("tdi_ai_testing.aws.secret_manager_helper.boto3.Session")
    def test_injects_into_environ(self, mock_session_cls):
        """load_secrets_to_env puts non-empty fields into os.environ."""
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_client = MagicMock()
        mock_session.client.return_value = mock_client

        mock_client.get_secret_value.return_value = {
            "SecretString": json.dumps({
                "LANGSMITH_API_KEY": "injected-key",
                "DEPLOYMENT_API_URL": "injected-url",
            })
        }

        count = SecretManagerHelper.load_secrets_to_env(["test-container"])

        assert count >= 2
        assert os.environ.get("LANGSMITH_API_KEY") == "injected-key"
        assert os.environ.get("DEPLOYMENT_API_URL") == "injected-url"

        # Cleanup
        os.environ.pop("LANGSMITH_API_KEY", None)
        os.environ.pop("DEPLOYMENT_API_URL", None)

    @patch("tdi_ai_testing.aws.secret_manager_helper.boto3.Session")
    def test_injects_unknown_dynamic_keys(self, mock_session_cls):
        """
        load_secrets_to_env injects ALL keys from AWS, including new dynamic keys.
        """
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_client = MagicMock()
        mock_session.client.return_value = mock_client

        mock_client.get_secret_value.return_value = {
            "SecretString": json.dumps({
                "LANGSMITH_API_KEY": "known-key",
                "TEST_CONFIG_NAME": "some-dynamic-value",
                "BRAND_NEW_FEATURE_FLAG": "true",
            })
        }

        count = SecretManagerHelper.load_secrets_to_env(["test-container"])

        assert count >= 3
        assert os.environ.get("LANGSMITH_API_KEY") == "known-key"
        assert os.environ.get("TEST_CONFIG_NAME") == "some-dynamic-value"
        assert os.environ.get("BRAND_NEW_FEATURE_FLAG") == "true"

        # Cleanup
        os.environ.pop("LANGSMITH_API_KEY", None)
        os.environ.pop("TEST_CONFIG_NAME", None)
        os.environ.pop("BRAND_NEW_FEATURE_FLAG", None)
