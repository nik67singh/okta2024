"""
slack_notify — CLI entrypoint for sending Slack notifications.

Sends a Slack message using :class:`tdi_ai_testing.aws.slack_helper.SlackHelper`.
Credentials are resolved automatically from AWS Secrets Manager via ``SLACK_SECRET_ARN``.

On success, the sent message's ``ts`` is printed to stdout (logging goes to stderr,
so this is safe to capture directly, e.g. ``TS=$(python -m ... )``). Pass that value
back in via ``--thread-ts`` to post a threaded reply instead of a new top-level message.

Usage:
    python -m tdi_ai_testing.tools.slack_notify \\
        --channel-id C07CXCEK30A \\
        --message ":greentick: Smoke tests passed"

    # Post a threaded reply to an earlier message:
    python -m tdi_ai_testing.tools.slack_notify \\
        --channel-id C07CXCEK30A \\
        --message "*Possible cause:* ..." \\
        --thread-ts "$TS"

Exit codes:
    0  — message sent successfully
    1  — message failed to send (error logged to stderr)
"""

import argparse
import logging
import os
import sys

from tdi_ai_testing.aws.slack_helper import SlackHelper

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tdi_ai_testing.tools.slack_notify",
        description="Send a Slack message via the Slack SDK using AWS Secrets Manager credentials.",
    )
    parser.add_argument(
        "--channel-id",
        required=True,
        help="Slack channel ID to send the message to (e.g. C07CXCEK30A)",
    )
    parser.add_argument(
        "--message",
        required=True,
        help="Message text to send (mrkdwn formatting supported)",
    )
    parser.add_argument(
        "--region",
        default=os.getenv("AWS_REGION", "us-west-2"),
        help="AWS region for Secrets Manager (default: AWS_REGION env var or us-west-2)",
    )
    parser.add_argument(
        "--thread-ts",
        default=None,
        help="ts of an existing message to reply to in-thread. Omit to post a new top-level message.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()

    overrides: dict = {}
    if args.region:
        overrides["Region"] = args.region

    logger.info("Sending Slack message to channel: %s", args.channel_id)

    ts = SlackHelper.send_message_with_ts(
        channel_id=args.channel_id,
        message=args.message,
        thread_ts=args.thread_ts,
        overrides=overrides if overrides else None,
    )

    if ts:
        logger.info("Slack message sent successfully.")
        print(ts)
        return 0
    else:
        logger.error("Failed to send Slack message to channel: %s", args.channel_id)
        return 1


if __name__ == "__main__":
    sys.exit(main())
