"""
resolve_slack_overrides — CLI to apply per-agent Slack secret overrides in CI.

Fetches the AWS secret named by --secret-name-locator (if any) and, for each of
SLACK_SECRET_ARN / SLACK_WEBHOOK_KEY / SLACK_CHANNEL_ID / SLACK_TAG it defines with
a non-empty value, appends an override line to $GITHUB_ENV so a later workflow
step's `${{ env.X }}` picks it up instead of the workflow's hardcoded shared default.

Never fails the job: a missing locator, a fetch error, or a secret defining
none of the override keys all fall through to keeping the existing defaults —
Slack routing is never load-bearing for CI/CD. Each case is logged so a
misconfigured secret is visible instead of silently swallowed.

Usage:
    python -m tdi_ai_testing.tools.resolve_slack_overrides \
        --secret-name-locator "$SECRET_NAME_LOCATOR" \
        --region "$AWS_REGION" --profile "$AWS_PROFILE"
"""

import argparse
import logging
import os
import sys

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
logger = logging.getLogger(__name__)

_OVERRIDE_KEYS = ("SLACK_SECRET_ARN", "SLACK_WEBHOOK_KEY", "SLACK_CHANNEL_ID", "SLACK_TAG")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tdi_ai_testing.tools.resolve_slack_overrides",
        description=(
            "Apply per-agent Slack secret overrides (SLACK_SECRET_ARN / "
            "SLACK_WEBHOOK_KEY / SLACK_CHANNEL_ID / SLACK_TAG) from a named AWS secret to $GITHUB_ENV."
        ),
    )
    parser.add_argument(
        "--secret-name-locator", default="",
        help="AWS Secrets Manager container to check for overrides. Empty = no-op.",
    )
    parser.add_argument("--region", default=os.getenv("AWS_REGION", "us-west-2"))
    parser.add_argument("--profile", default=os.getenv("AWS_PROFILE"))
    return parser


def main() -> int:
    args = build_parser().parse_args()

    if not args.secret_name_locator:
        logger.info("No SECRET_NAME_LOCATOR provided — skipping Slack secret overrides.")
        return 0

    overrides = {}
    if args.region:
        overrides["Region"] = args.region
    if args.profile:
        overrides["AwsSSOProfileName"] = args.profile

    try:
        helper = SecretManagerHelper(overrides=overrides)
        secret = helper.fetch_secrets([args.secret_name_locator])
    except Exception as exc:
        logger.warning(
            "Could not fetch secret '%s' for Slack overrides (%s) — keeping workflow defaults.",
            args.secret_name_locator, exc,
        )
        return 0

    found = {key: secret[key] for key in _OVERRIDE_KEYS if secret.get(key)}
    if not found:
        logger.warning(
            "Secret '%s' defines none of %s — keeping workflow defaults.",
            args.secret_name_locator, _OVERRIDE_KEYS,
        )
        return 0

    github_env = os.environ.get("GITHUB_ENV")
    if not github_env:
        logger.warning("GITHUB_ENV not set — printing overrides instead of writing them.")
        for key, value in found.items():
            print(f"{key}={value}")
        return 0

    with open(github_env, "a", encoding="utf-8") as f:
        for key, value in found.items():
            f.write(f"{key}={value}\n")
    logger.info("Applied Slack overrides from '%s': %s", args.secret_name_locator, sorted(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
