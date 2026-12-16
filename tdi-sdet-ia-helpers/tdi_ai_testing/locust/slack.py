"""
Test run Slack notifications for the Locust Tests UI.
"""
from tdi_ai_testing.aws.slack_helper import SlackHelper


def send_slack_notification_on_start(
        agent: str,
        test_mode: str,
        env: str,
        url: str,
        channel_id: str,
        additional: str,
    ) -> bool:
    message = (
        f":info-circle: Running Locust test\n"
        f"<{url}|View run>"
        f"```"
        f"Agent: {agent}\n"
        f"Mode: {test_mode}\n"
        f"Environment: {env}\n"
        f"{additional}"
        f"```"
    )

    return SlackHelper.send_message(channel_id=channel_id, message=message)


def send_slack_notification_on_end(
        run_record: dict,
        fail_threshold: float,
        mode: str,
        channel_id: str,
    ) -> bool:
    if mode == "disabled":
        return False

    total_sent = run_record.get("total_sent", 0)
    total_ok = run_record.get("total_ok", 0)
    success_rate_pct = (total_ok / total_sent * 100) if total_sent else 0
    failed = success_rate_pct < fail_threshold

    if mode == "fail_only" and not failed:
        return False

    icon = ":red_circle:" if failed else ":white_check_mark:"
    status = "Locust test " + ("failed" if failed else "succeeded")

    links = f"<{run_record.get('history_url', '')}|View run in History>"
    report_url = run_record.get("report_url")
    if report_url:
        links += f" | <{report_url}|View full report>"

    message = (
        f"{icon} {status}\n"
        f"{links}"
        f"```"
        f"Agent: {run_record.get('agent', 'unknown')}\n"
        f"Mode: {run_record.get('mode', 'unknown')}\n"
        f"Environment: {run_record.get('environment', 'unknown')}\n"
        f"Success rate: {success_rate_pct:.1f}% (threshold {fail_threshold}%)"
        f"```"
    )

    return SlackHelper.send_message(channel_id=channel_id, message=message)
