"""
Slack Helper — Send Slack messages via Slack SDK authenticated with AWS Secrets Manager.

Credential resolution:
  1. ``load_dotenv(config/.env)`` is called to read environment variables.
  2. ``SLACK_SECRET_ARN`` env var → AWS Secrets Manager → ``SLACK_BOT_TOKEN``.
  3. Region and AwsSSOProfileName are read from env vars.
  4. Code-level ``overrides`` dict can override any setting.
  5. Falls back to the default credential chain for CI/CD / EKS Pod Identity.

Usage:
    from tdi_ai_testing.aws.slack_helper import SlackHelper

    # One-liner: send a message to a Slack channel
    SlackHelper.send_message(channel_id="C07CXCEK30A", message=":greentick: Tests passed")
"""

import json
import logging
import os
from pathlib import Path
from typing import Dict, Optional

import boto3
from dotenv import load_dotenv
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

logger = logging.getLogger(__name__)

# Resolve config/.env relative to the repo root (two levels up from this file)
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DOT_ENV_PATH = _REPO_ROOT / "config" / ".env"


class SlackHelper:
    """Send messages to Slack using the Slack SDK, authenticated via AWS Secrets Manager."""

    def __init__(self, overrides: Optional[Dict[str, str]] = None):
        """
        Initialise the helper.

        Parameters
        ----------
        overrides : dict | None
            Optional overrides.  Recognised keys:
            ``Region``, ``AwsSSOProfileName``, ``SLACK_SECRET_ARN``, ``SLACK_BOT_TOKEN``.
        """
        # 1. Load config/.env → environment variables
        load_dotenv(dotenv_path=_DOT_ENV_PATH, override=False)

        # 2. Capture settings (Env Vars > Defaults)
        self.region: str = os.getenv("Region", os.getenv("AWS_REGION", "us-west-2"))
        self.profile: Optional[str] = os.getenv(
            "AwsSSOProfileName", os.getenv("AWS_PROFILE")
        )
        self.secret_arn: Optional[str] = os.getenv("SLACK_SECRET_ARN")

        # 3. Apply code-level overrides
        self.overrides: Dict[str, str] = overrides or {}
        if "Region" in self.overrides:
            self.region = self.overrides["Region"]
        if "AwsSSOProfileName" in self.overrides:
            self.profile = self.overrides["AwsSSOProfileName"]
        if "SLACK_SECRET_ARN" in self.overrides:
            self.secret_arn = self.overrides["SLACK_SECRET_ARN"]

        # 4. Resolve bot token and build WebClient
        bot_token = self.overrides.get("SLACK_BOT_TOKEN") or self._resolve_bot_token()
        self._client = WebClient(token=bot_token)

    # ------------------------------------------------------------------
    # Token resolution
    # ------------------------------------------------------------------
    def _resolve_bot_token(self) -> str:
        """
        Fetch ``SLACK_BOT_TOKEN`` from AWS Secrets Manager.

        Returns
        -------
        str
            The Slack bot token value.

        Raises
        ------
        ValueError
            If the secret ARN is missing or the token key is not found in the secret.
        """
        if not self.secret_arn:
            raise ValueError(
                "SLACK_SECRET_ARN is not set. "
                "Provide it via env var, config/.env, or the overrides dict."
            )

        logger.info("Fetching SLACK_BOT_TOKEN from secret: %s", self.secret_arn)

        sm_client = self._build_sm_client()
        try:
            response = sm_client.get_secret_value(SecretId=self.secret_arn)
        except Exception as exc:
            raise RuntimeError(
                f"Failed to fetch secret '{self.secret_arn}': {exc}"
            ) from exc

        secret_string = response.get("SecretString", "")
        try:
            data = json.loads(secret_string)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Secret '{self.secret_arn}' is not valid JSON."
            ) from exc

        if not isinstance(data, dict) or "SLACK_BOT_TOKEN" not in data:
            raise ValueError(
                f"'SLACK_BOT_TOKEN' key not found in secret '{self.secret_arn}'. "
                f"Available keys: {list(data.keys()) if isinstance(data, dict) else 'N/A'}"
            )

        return data["SLACK_BOT_TOKEN"]

    # ------------------------------------------------------------------
    # Client factory
    # ------------------------------------------------------------------
    def _build_sm_client(self):
        """Create a boto3 Secrets Manager client."""
        if self._is_valid_profile(self.profile):
            logger.info(
                "SecretsManager client → Region: %s  Profile: %s",
                self.region,
                self.profile,
            )
            session = boto3.Session(profile_name=self.profile, region_name=self.region)
        else:
            logger.info(
                "SecretsManager client → Region: %s  (default credentials)",
                self.region,
            )
            session = boto3.Session(region_name=self.region)
        return session.client("secretsmanager")

    # ------------------------------------------------------------------
    # Send
    # ------------------------------------------------------------------
    def _post(self, channel_id: str, message: str, thread_ts: Optional[str] = None) -> Optional[str]:
        """
        Dispatch the message via ``chat_postMessage``, optionally as a threaded reply.

        Parameters
        ----------
        channel_id : str
            Slack channel ID (e.g. ``C07CXCEK30A``).
        message : str
            Message text (supports mrkdwn formatting).
        thread_ts : str | None
            ``ts`` of an existing message to reply to in-thread. ``None`` posts a
            new top-level message.

        Returns
        -------
        str | None
            The sent message's ``ts`` on success, ``None`` if the Slack API returned
            an error.
        """
        kwargs = {"channel": channel_id, "text": message, "mrkdwn": True}
        if thread_ts:
            kwargs["thread_ts"] = thread_ts
        try:
            response = self._client.chat_postMessage(**kwargs)
            ts = response.get("ts")
            logger.info("Slack message sent to %s — ts: %s", channel_id, ts)
            return ts
        except SlackApiError as exc:
            logger.warning(
                "Slack API error sending to %s: %s",
                channel_id,
                exc.response["error"],
            )
            return None
        except Exception as exc:
            logger.warning(
                "Unexpected error sending Slack message to %s: %s",
                channel_id,
                exc,
            )
            return None

    def _send(self, channel_id: str, message: str) -> bool:
        """
        Dispatch the message via ``chat_postMessage``.

        Parameters
        ----------
        channel_id : str
            Slack channel ID (e.g. ``C07CXCEK30A``).
        message : str
            Message text (supports mrkdwn formatting).

        Returns
        -------
        bool
            ``True`` on success, ``False`` if the Slack API returned an error.
        """
        return self._post(channel_id=channel_id, message=message) is not None

    @staticmethod
    def oncall_mention_suffix(passed: bool, prefix: str = " cc: ") -> str:
        """
        Build an on-call mention suffix for a failure notification, or ``""`` on
        a passing run. Reads ``SLACK_TAG`` from the environment — unset/empty
        means no mention is appended, so callers never need their own guard.

        Parameters
        ----------
        passed : bool
            Whether the run this notification is for passed.
        prefix : str
            Text to prepend to the mention string (default matches this
            repo's existing "cc: <mentions>" convention).

        Returns
        -------
        str
            e.g. ``" cc: <@U0123456>"`` on failure with ``SLACK_TAG`` set, else ``""``.
        """
        if passed:
            return ""
        # Unlike send_message/send_message_with_ts, this is a pure string-builder
        # with no SlackHelper(...) instantiation of its own — load config/.env here
        # too, or a locally-set SLACK_TAG would be invisible to this call even
        # though it's visible by the time send_message_with_ts runs moments later.
        load_dotenv(dotenv_path=_DOT_ENV_PATH, override=False)
        slack_tag = os.environ.get("SLACK_TAG", "")
        return f"{prefix}{slack_tag}" if slack_tag else ""

    @staticmethod
    def send_message(
        channel_id: str,
        message: str,
        overrides: Optional[Dict[str, str]] = None,
    ) -> bool:
        """
        Send a Slack message.  The caller composes the message; this helper sends it.

        Parameters
        ----------
        channel_id : str
            Slack channel ID (e.g. ``C07CXCEK30A``).
        message : str
            Message text (supports mrkdwn formatting).
        overrides : dict | None
            Optional overrides passed directly to :class:`SlackHelper.__init__`.

        Returns
        -------
        bool
            ``True`` on success, ``False`` on failure (logs warning, never raises).
        """
        try:
            helper = SlackHelper(overrides=overrides)
            return helper._send(channel_id=channel_id, message=message)
        except Exception as exc:
            logger.warning("SlackHelper initialisation failed: %s", exc)
            return False

    @staticmethod
    def send_message_with_ts(
        channel_id: str,
        message: str,
        thread_ts: Optional[str] = None,
        overrides: Optional[Dict[str, str]] = None,
    ) -> Optional[str]:
        """
        Like :meth:`send_message`, but returns the sent message's ``ts`` instead of
        a bool — pass it back in as ``thread_ts`` on a later call to post a threaded
        reply (e.g. a Slack summary followed by an LLM failure analysis in-thread).

        Parameters
        ----------
        channel_id : str
            Slack channel ID (e.g. ``C07CXCEK30A``).
        message : str
            Message text (supports mrkdwn formatting).
        thread_ts : str | None
            ``ts`` of an existing message to reply to in-thread. ``None`` posts a
            new top-level message.
        overrides : dict | None
            Optional overrides passed directly to :class:`SlackHelper.__init__`.

        Returns
        -------
        str | None
            The sent message's ``ts`` on success, ``None`` on failure (logs warning,
            never raises).
        """
        try:
            helper = SlackHelper(overrides=overrides)
            return helper._post(channel_id=channel_id, message=message, thread_ts=thread_ts)
        except Exception as exc:
            logger.warning("SlackHelper initialisation failed: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------
    @staticmethod
    def _is_valid_profile(profile: Optional[str]) -> bool:
        """Return True if the profile string looks like a real SSO profile."""
        if not profile:
            return False
        if "${" in profile:
            return False
        if "jenkins" in profile.lower():
            return False
        return True
