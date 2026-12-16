"""
Unit tests for tdi_ai_testing.locust.slack.send_slack_notification.

Coverage
--------
- mode == "disabled" never notifies
- mode == "fail_only" notifies only when the run's success rate is below threshold
- mode == "all_runs" always notifies regardless of pass/fail
- success-rate percentage math (total_ok/total_sent * 100 vs. a 0-100 threshold)
"""
from unittest.mock import patch

import pytest

from tdi_ai_testing.locust import slack


def _run_record(total_sent=100, total_ok=90, **overrides):
    record = {
        "run_id": "okta-one-20260101-000000-abcdef",
        "mode": "rps",
        "agent": "okta-one",
        "environment": "dev",
        "history_url": "https://locust.invalid/history/okta-one-20260101-000000-abcdef",
        "total_sent": total_sent,
        "total_ok": total_ok,
    }
    record.update(overrides)
    return record


class TestDisabledMode:
    def test_never_notifies(self):
        with patch.object(slack.SlackHelper, "send_message") as mock_send:
            result = slack.send_slack_notification_on_end(_run_record(), 20, "disabled", "C123")
        assert result is False
        mock_send.assert_not_called()


class TestFailOnlyMode:
    def test_passing_run_does_not_notify(self):
        # 90% success >= 20% threshold -> not failed
        with patch.object(slack.SlackHelper, "send_message") as mock_send:
            result = slack.send_slack_notification_on_end(_run_record(total_ok=90), 20, "fail_only", "C123")
        assert result is False
        mock_send.assert_not_called()

    def test_failing_run_notifies(self):
        # 10% success < 20% threshold -> failed
        with patch.object(slack.SlackHelper, "send_message", return_value=True) as mock_send:
            result = slack.send_slack_notification_on_end(_run_record(total_ok=10), 20, "fail_only", "C123")
        assert result is True
        mock_send.assert_called_once()
        assert mock_send.call_args.kwargs["channel_id"] == "C123"
        message = mock_send.call_args.kwargs["message"]
        assert "failed" in message
        assert "okta-one" in message
        assert "rps" in message
        assert "dev" in message
        assert "https://locust.invalid/history/okta-one-20260101-000000-abcdef" in message


class TestAllRunsMode:
    def test_notifies_on_passing_run(self):
        with patch.object(slack.SlackHelper, "send_message", return_value=True) as mock_send:
            result = slack.send_slack_notification_on_end(_run_record(total_ok=90), 20, "all_runs", "C123")
        assert result is True
        message = mock_send.call_args.kwargs["message"]
        assert "succeeded" in message

    def test_notifies_on_failing_run(self):
        with patch.object(slack.SlackHelper, "send_message", return_value=True) as mock_send:
            result = slack.send_slack_notification_on_end(_run_record(total_ok=10), 20, "all_runs", "C123")
        assert result is True
        message = mock_send.call_args.kwargs["message"]
        assert "failed" in message


class TestSuccessRateMath:
    def test_success_rate_is_a_percentage_not_a_ratio(self):
        # 90/100 = 90% success, well above a 20% threshold -> not failed even though
        # the raw ratio (0.9) is < 20 if compared without the *100 fix.
        with patch.object(slack.SlackHelper, "send_message", return_value=True) as mock_send:
            slack.send_slack_notification_on_end(_run_record(total_sent=100, total_ok=90), 20, "all_runs", "C123")
        message = mock_send.call_args.kwargs["message"]
        assert "succeeded" in message
        assert "90.0%" in message

    def test_zero_total_sent_is_treated_as_failed_without_dividing_by_zero(self):
        with patch.object(slack.SlackHelper, "send_message", return_value=True) as mock_send:
            slack.send_slack_notification_on_end(_run_record(total_sent=0, total_ok=0), 20, "all_runs", "C123")
        message = mock_send.call_args.kwargs["message"]
        assert "failed" in message
