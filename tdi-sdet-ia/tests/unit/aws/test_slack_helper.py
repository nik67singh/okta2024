"""
Unit tests for tdi_ai_testing.aws.slack_helper.SlackHelper.

All AWS and Slack SDK calls are mocked — no real credentials required.
"""

from __future__ import annotations

import json
import os
from unittest.mock import MagicMock, patch

import pytest
from slack_sdk.errors import SlackApiError

from tdi_ai_testing.aws.slack_helper import SlackHelper

# Canonical patch targets
_BOTO3_SESSION = "tdi_ai_testing.aws.slack_helper.boto3.Session"
_WEBCLIENT = "tdi_ai_testing.aws.slack_helper.WebClient"


# ---------------------------------------------------------------------------
# Shared fixture
# ---------------------------------------------------------------------------

@pytest.fixture()
def helper():
    """
    Return a SlackHelper with fully mocked AWS and Slack SDK clients.

    The fixture wires:
      - ``boto3.Session`` → mocked Secrets Manager client
      - ``WebClient`` → mocked Slack client
    """
    slack_secret = json.dumps({"SLACK_BOT_TOKEN": "xoxb-test-token-123"})

    with (
        patch(_BOTO3_SESSION) as mock_session_cls,
        patch(_WEBCLIENT) as mock_webclient_cls,
    ):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_sm_client = MagicMock()
        mock_session.client.return_value = mock_sm_client
        mock_sm_client.get_secret_value.return_value = {"SecretString": slack_secret}

        mock_slack = MagicMock()
        mock_webclient_cls.return_value = mock_slack

        h = SlackHelper(
            overrides={
                "Region": "us-west-2",
                "SLACK_SECRET_ARN": "arn:aws:secretsmanager:us-west-2:000000000000:secret:SlackConnections-test",
            }
        )
        h._mock_sm = mock_sm_client
        h._mock_slack = mock_slack
        yield h


# ---------------------------------------------------------------------------
# TestSlackHelperInit
# ---------------------------------------------------------------------------

class TestSlackHelperInit:
    """Verify that __init__ reads env vars, applies overrides, and builds clients."""

    @patch("tdi_ai_testing.aws.slack_helper.load_dotenv")
    @patch(_BOTO3_SESSION)
    @patch(_WEBCLIENT)
    def test_reads_slack_secret_arn_from_env(self, mock_wc_cls, mock_session_cls, _mock_dotenv):
        """SLACK_SECRET_ARN and AWS_REGION are read from environment variables.

        load_dotenv is mocked so the real config/.env cannot bleed in Region or
        AWS_REGION values that would shadow the patch.dict entries.
        """
        slack_secret = json.dumps({"SLACK_BOT_TOKEN": "xoxb-env-token"})

        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_sm = MagicMock()
        mock_session.client.return_value = mock_sm
        mock_sm.get_secret_value.return_value = {"SecretString": slack_secret}
        mock_wc_cls.return_value = MagicMock()

        with patch.dict(
            os.environ,
            {
                "SLACK_SECRET_ARN": "arn:aws:secretsmanager:us-west-2:111:secret:MySlack",
                "AWS_REGION": "us-east-1",
            },
            clear=False,
        ):
            # Remove Region key if present so AWS_REGION takes effect
            os.environ.pop("Region", None)
            h = SlackHelper()

        assert h.secret_arn == "arn:aws:secretsmanager:us-west-2:111:secret:MySlack"
        assert h.region == "us-east-1"

    @patch(_BOTO3_SESSION)
    @patch(_WEBCLIENT)
    def test_override_takes_precedence_over_env(self, mock_wc_cls, mock_session_cls):
        """Code-level override values replace env var values."""
        slack_secret = json.dumps({"SLACK_BOT_TOKEN": "xoxb-override-token"})

        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_sm = MagicMock()
        mock_session.client.return_value = mock_sm
        mock_sm.get_secret_value.return_value = {"SecretString": slack_secret}
        mock_wc_cls.return_value = MagicMock()

        with patch.dict(os.environ, {"AWS_REGION": "us-east-1", "SLACK_SECRET_ARN": "arn:env"}):
            h = SlackHelper(
                overrides={
                    "Region": "ap-southeast-2",
                    "SLACK_SECRET_ARN": "arn:override",
                }
            )

        assert h.region == "ap-southeast-2"
        assert h.secret_arn == "arn:override"

    @patch(_BOTO3_SESSION)
    @patch(_WEBCLIENT)
    def test_token_override_skips_secrets_manager(self, mock_wc_cls, mock_session_cls):
        """When SLACK_BOT_TOKEN is in overrides, Secrets Manager is never called."""
        mock_wc_cls.return_value = MagicMock()

        SlackHelper(overrides={"SLACK_BOT_TOKEN": "xoxb-direct-token"})

        mock_session_cls.assert_not_called()

    @patch(_BOTO3_SESSION)
    @patch(_WEBCLIENT)
    def test_uses_profile_when_valid(self, mock_wc_cls, mock_session_cls):
        """A valid AwsSSOProfileName causes a profiled boto3.Session."""
        slack_secret = json.dumps({"SLACK_BOT_TOKEN": "xoxb-profile-token"})

        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_sm = MagicMock()
        mock_session.client.return_value = mock_sm
        mock_sm.get_secret_value.return_value = {"SecretString": slack_secret}
        mock_wc_cls.return_value = MagicMock()

        SlackHelper(
            overrides={
                "AwsSSOProfileName": "okta-bt-ia-devprod-cicd",
                "SLACK_SECRET_ARN": "arn:aws:secretsmanager:us-west-2:000:secret:X",
            }
        )

        mock_session_cls.assert_called_once_with(
            profile_name="okta-bt-ia-devprod-cicd",
            region_name="us-west-2",
        )

    @patch(_BOTO3_SESSION)
    @patch(_WEBCLIENT)
    def test_falls_back_to_default_chain_for_invalid_profile(self, mock_wc_cls, mock_session_cls):
        """A Jenkins / placeholder profile causes the default credential chain."""
        slack_secret = json.dumps({"SLACK_BOT_TOKEN": "xoxb-chain-token"})

        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_sm = MagicMock()
        mock_session.client.return_value = mock_sm
        mock_sm.get_secret_value.return_value = {"SecretString": slack_secret}
        mock_wc_cls.return_value = MagicMock()

        SlackHelper(
            overrides={
                "AwsSSOProfileName": "jenkins",
                "SLACK_SECRET_ARN": "arn:aws:secretsmanager:us-west-2:000:secret:X",
            }
        )

        # No profile_name kwarg — only region_name
        mock_session_cls.assert_called_once_with(region_name="us-west-2")


# ---------------------------------------------------------------------------
# TestResolveSlackToken
# ---------------------------------------------------------------------------

class TestResolveSlackToken:
    """Verify token resolution from Secrets Manager."""

    def test_returns_slack_bot_token(self, helper):
        """_resolve_bot_token returns the SLACK_BOT_TOKEN value from the secret."""
        helper._mock_sm.get_secret_value.return_value = {
            "SecretString": json.dumps({"SLACK_BOT_TOKEN": "xoxb-resolved-token"})
        }
        token = helper._resolve_bot_token()
        assert token == "xoxb-resolved-token"

    def test_raises_when_secret_arn_missing(self):
        """ValueError is raised when SLACK_SECRET_ARN is not set."""
        with patch(_WEBCLIENT):
            h = SlackHelper(overrides={"SLACK_BOT_TOKEN": "dummy"})
            h.secret_arn = None

        with pytest.raises(ValueError, match="SLACK_SECRET_ARN"):
            h._resolve_bot_token()

    def test_raises_when_token_key_missing(self, helper):
        """ValueError is raised when the secret JSON has no SLACK_BOT_TOKEN key."""
        helper._mock_sm.get_secret_value.return_value = {
            "SecretString": json.dumps({"SLACK_SIGNING_SECRET": "some-signing-secret"})
        }
        with pytest.raises(ValueError, match="SLACK_BOT_TOKEN"):
            helper._resolve_bot_token()

    def test_raises_when_secret_is_not_json(self, helper):
        """ValueError is raised when the secret value is not valid JSON."""
        helper._mock_sm.get_secret_value.return_value = {
            "SecretString": "not-valid-json"
        }
        with pytest.raises(ValueError, match="not valid JSON"):
            helper._resolve_bot_token()

    def test_raises_when_aws_call_fails(self, helper):
        """RuntimeError is raised when Secrets Manager returns an error."""
        helper._mock_sm.get_secret_value.side_effect = Exception("AccessDenied")
        with pytest.raises(RuntimeError, match="AccessDenied"):
            helper._resolve_bot_token()


# ---------------------------------------------------------------------------
# TestSlackHelperSendMessage — instance method _send
# ---------------------------------------------------------------------------

class TestSlackHelperSend:
    """Verify the internal _send method behaviour."""

    def test_calls_chat_post_message_with_correct_args(self, helper):
        """_send calls chat_postMessage with the channel ID and message text."""
        helper._mock_slack.chat_postMessage.return_value = {"ts": "12345.678", "ok": True}

        result = helper._send(channel_id="C07CXCEK30A", message="hello world")

        helper._mock_slack.chat_postMessage.assert_called_once_with(
            channel="C07CXCEK30A",
            text="hello world",
            mrkdwn=True,
        )
        assert result is True

    def test_returns_true_on_success(self, helper):
        """_send returns True when the Slack API succeeds."""
        helper._mock_slack.chat_postMessage.return_value = {"ts": "99999.000", "ok": True}
        assert helper._send(channel_id="C01ABC", message="ping") is True

    def test_returns_false_on_slack_api_error(self, helper):
        """_send returns False (not raises) when SlackApiError is raised."""
        error_response = {"ok": False, "error": "channel_not_found"}
        helper._mock_slack.chat_postMessage.side_effect = SlackApiError(
            message="channel_not_found",
            response=error_response,
        )
        assert helper._send(channel_id="CINVALID", message="ping") is False

    def test_returns_false_on_unexpected_exception(self, helper):
        """_send returns False (not raises) for any unexpected exception."""
        helper._mock_slack.chat_postMessage.side_effect = RuntimeError("network timeout")
        assert helper._send(channel_id="C01ABC", message="ping") is False

    def test_logs_warning_on_slack_api_error(self, helper, caplog):
        """_send logs a warning message on SlackApiError."""
        import logging

        error_response = {"ok": False, "error": "not_authed"}
        helper._mock_slack.chat_postMessage.side_effect = SlackApiError(
            message="not_authed",
            response=error_response,
        )
        with caplog.at_level(logging.WARNING, logger="tdi_ai_testing.aws.slack_helper"):
            helper._send(channel_id="C01ABC", message="ping")

        assert any("not_authed" in record.message for record in caplog.records)


# ---------------------------------------------------------------------------
# TestSlackHelperSendMessage — static method
# ---------------------------------------------------------------------------

class TestSlackHelperSendMessage:
    """Verify the public static send_message facade."""

    @patch(_BOTO3_SESSION)
    @patch(_WEBCLIENT)
    def test_sends_message_and_returns_true(self, mock_wc_cls, mock_session_cls):
        """send_message returns True when the Slack API succeeds."""
        slack_secret = json.dumps({"SLACK_BOT_TOKEN": "xoxb-static-token"})

        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_sm = MagicMock()
        mock_session.client.return_value = mock_sm
        mock_sm.get_secret_value.return_value = {"SecretString": slack_secret}

        mock_slack = MagicMock()
        mock_wc_cls.return_value = mock_slack
        mock_slack.chat_postMessage.return_value = {"ts": "111.222", "ok": True}

        result = SlackHelper.send_message(
            channel_id="C07CXCEK30A",
            message=":greentick: All tests passed",
            overrides={
                "Region": "us-west-2",
                "SLACK_SECRET_ARN": "arn:aws:secretsmanager:us-west-2:000:secret:X",
            },
        )

        assert result is True
        mock_slack.chat_postMessage.assert_called_once_with(
            channel="C07CXCEK30A",
            text=":greentick: All tests passed",
            mrkdwn=True,
        )

    @patch(_BOTO3_SESSION)
    @patch(_WEBCLIENT)
    def test_returns_false_when_init_raises(self, mock_wc_cls, mock_session_cls):
        """send_message returns False (not raises) when SlackHelper init fails."""
        # Simulate missing SLACK_SECRET_ARN — no overrides provided
        mock_wc_cls.return_value = MagicMock()

        with patch.dict(os.environ, {}, clear=True):
            result = SlackHelper.send_message(
                channel_id="C07CXCEK30A",
                message="test",
            )

        assert result is False

    @patch(_BOTO3_SESSION)
    @patch(_WEBCLIENT)
    def test_returns_false_on_slack_api_failure(self, mock_wc_cls, mock_session_cls):
        """send_message returns False when the Slack API returns an error."""
        slack_secret = json.dumps({"SLACK_BOT_TOKEN": "xoxb-err-token"})

        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_sm = MagicMock()
        mock_session.client.return_value = mock_sm
        mock_sm.get_secret_value.return_value = {"SecretString": slack_secret}

        mock_slack = MagicMock()
        mock_wc_cls.return_value = mock_slack
        mock_slack.chat_postMessage.side_effect = SlackApiError(
            message="channel_not_found",
            response={"ok": False, "error": "channel_not_found"},
        )

        result = SlackHelper.send_message(
            channel_id="CINVALID",
            message="test",
            overrides={
                "Region": "us-west-2",
                "SLACK_SECRET_ARN": "arn:aws:secretsmanager:us-west-2:000:secret:X",
            },
        )

        assert result is False


# ---------------------------------------------------------------------------
# TestIsValidProfile
# ---------------------------------------------------------------------------

class TestIsValidProfile:
    """Verify the _is_valid_profile guard."""

    def test_none_is_invalid(self):
        assert SlackHelper._is_valid_profile(None) is False

    def test_empty_string_is_invalid(self):
        assert SlackHelper._is_valid_profile("") is False

    def test_placeholder_braces_is_invalid(self):
        assert SlackHelper._is_valid_profile("${AWS_PROFILE}") is False

    def test_jenkins_is_invalid(self):
        assert SlackHelper._is_valid_profile("jenkins") is False

    def test_jenkins_mixed_case_is_invalid(self):
        assert SlackHelper._is_valid_profile("Jenkins-CI") is False

    def test_real_okta_profile_is_valid(self):
        assert SlackHelper._is_valid_profile("okta-bt-ia-devprod-cicd") is True
