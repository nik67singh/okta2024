"""
Secret Manager Helper — Fetch secrets from AWS Secrets Manager and inject into os.environ.

Credential resolution:
  1. ``load_dotenv(config/.env)`` is called to read environment variables.
  2. Region and AwsSSOProfileName are read from env vars.
  3. Code-level ``overrides`` dict can override any setting.
  4. Falls back to the default credential chain for CI/CD / EKS Pod Identity.

Usage:
    from framework.aws import SecretManagerHelper

    # One-liner: fetch secrets defined by SecretNameLocator in .env → os.environ
    SecretManagerHelper.load_secrets_to_env()

    # Or fetch specific secret containers
    SecretManagerHelper.load_secrets_to_env(["MySecret1", "MySecret2"])
"""

import json
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional

import boto3
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Resolve config/.env relative to the repo root (two levels up from this file)
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DOT_ENV_PATH = _REPO_ROOT / "config" / ".env"

# Process-wide record of SECRET_NAME_LOCATOR values already loaded via a no-args
# load_secrets_to_env() call. Several independent pytest_configure hooks can each call
# load_secrets_to_env() with no explicit target (root conftest.py, plus e.g.
# tdi_ai_testing/integration/security/conftest.py, when a package-shipped conftest covers
# a gap the caller repo's own root conftest doesn't) — without this, each one opens its own
# boto3 client and re-fetches the same container, doubling (or worse) startup latency and
# Secrets Manager API calls for no behavioural benefit, since the second call only
# re-writes the same keys with the same values. Calls that pass an explicit
# target_secrets_list are never added here — see load_secrets_to_env's docstring.
_loaded_containers: set[str] = set()


class SecretManagerHelper:
    """Fetch secrets from AWS Secrets Manager."""

    def __init__(self, overrides: Optional[Dict[str, str]] = None):
        """
        Initialise the helper.

        Parameters
        ----------
        overrides : dict | None
            Optional overrides.  Recognised keys:
            ``Region``, ``AwsSSOProfileName``, ``SecretNameLocator``.
        """
        # 1. Load config/.env → environment variables
        load_dotenv(dotenv_path=_DOT_ENV_PATH, override=False)

        # 2. Capture settings (Env Vars > Defaults)
        self.region: str = os.getenv("Region", os.getenv("AWS_REGION", "us-west-2"))
        self.profile: Optional[str] = os.getenv(
            "AwsSSOProfileName", os.getenv("AWS_PROFILE")
        )

        # 3. Apply code-level overrides
        self.overrides: Dict[str, str] = overrides or {}
        if "Region" in self.overrides:
            self.region = self.overrides["Region"]
        if "AwsSSOProfileName" in self.overrides:
            self.profile = self.overrides["AwsSSOProfileName"]

        # 4. Build client
        self._client = self._build_client()

    # ------------------------------------------------------------------
    # Client factory
    # ------------------------------------------------------------------
    def _build_client(self):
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
    # Fetch
    # ------------------------------------------------------------------
    def _fetch_raw(self, secret_names: Optional[List[str]] = None) -> Dict[str, str]:
        """
        Fetch one or more secret containers and return the merged raw key-value dict.

        This is the single source of truth for AWS fetching. Both ``fetch_secrets``
        and ``load_secrets_to_env`` delegate here so every key returned by AWS is
        available immediately.

        Parameters
        ----------
        secret_names : list[str] | None
            Explicit list of secret container names.  When ``None``, falls back to
            the ``SECRET_NAME_LOCATOR`` override or env-var.
        """
        if not secret_names:
            locator = self.overrides.get("SECRET_NAME_LOCATOR") or os.getenv(
                "SECRET_NAME_LOCATOR"
            )
            if locator:
                secret_names = [locator]
            else:
                logger.error(
                    "No secret names provided and 'SECRET_NAME_LOCATOR' is missing in .env"
                )
                return {}

        master_credentials: Dict[str, str] = {}

        for secret_name in secret_names:
            logger.info("Fetching secret container: '%s'...", secret_name)
            try:
                response = self._client.get_secret_value(SecretId=secret_name)

                if "SecretString" in response:
                    try:
                        data = json.loads(response["SecretString"])
                        if isinstance(data, dict):
                            master_credentials.update(data)
                            logger.info(
                                "Loaded %d keys from '%s'", len(data), secret_name
                            )
                    except json.JSONDecodeError:
                        logger.error(
                            "SKIPPING '%s': content is not valid JSON.", secret_name
                        )

            except Exception as e:
                logger.error("Failed to fetch '%s': %s", secret_name, e)

        return master_credentials

    def fetch_secrets(self, secret_names: Optional[List[str]] = None) -> Dict[str, str]:
        """
        Fetch one or more secret containers and return a merged key-value dictionary.

        Keys are not filtered. This method returns all keys received from AWS.

        Parameters
        ----------
        secret_names : list[str] | None
            Explicit list of secret container names.  When ``None``, falls back
            to the ``SecretNameLocator`` override or env-var.
        """
        return self._fetch_raw(secret_names)

    def write_secret_key(self, secret_name: str, key: str, value: str) -> None:
        """
        Merge ``{key: value}`` into ``secret_name``'s JSON payload and write it back.

        Reads the current contents first so unrelated keys already stored in the
        secret (e.g. credentials) are preserved rather than clobbered.
        """
        current = self._fetch_raw([secret_name])
        current[key] = value
        self._client.put_secret_value(SecretId=secret_name, SecretString=json.dumps(current))

    # ------------------------------------------------------------------
    # Inject into os.environ
    # ------------------------------------------------------------------
    @staticmethod
    def load_secrets_to_env(target_secrets_list: Optional[List[str]] = None) -> int:
        """
        Fetch secrets and inject **all** non-empty key-value pairs into ``os.environ``.

        Injection is dynamic — every key returned by AWS Secrets Manager is
        written to the environment. This means new key-pairs added in AWS are
        immediately available as ``os.environ["MY_NEW_KEY"]`` without any code change.

        Idempotent per process for the IMPLICIT-locator case only (``target_secrets_list``
        omitted): once ``os.environ["SECRET_NAME_LOCATOR"]``'s container has been loaded
        this way, a later no-args call is a no-op that skips the AWS fetch entirely
        (returns 0). This matters because several independent pytest_configure hooks can
        each call ``load_secrets_to_env()`` with no target — they all resolve to the same
        SECRET_NAME_LOCATOR container, so without the cache each one would open its own
        boto3 client and re-fetch it, purely doubling latency and API calls.

        Calls that pass an explicit ``target_secrets_list`` are NEVER cached and always
        fetch — that path is used for one-off/secondary containers (e.g. a LangSmith
        secret alongside the main credentials one), where a caller naming a container
        explicitly is asking for that fetch, not opting into the base-container guard.

        Parameters
        ----------
        target_secrets_list : list[str] | None
            Explicit list of secret container names.

        Returns
        -------
        int
            Number of environment variables injected. 0 if the implicit-locator container
            was already loaded earlier in the process (see above).
        """
        if target_secrets_list is None:
            locator = os.getenv("SECRET_NAME_LOCATOR", "")
            if locator in _loaded_containers:
                logger.info(
                    "Secrets for locator '%s' already loaded this process — skipping re-fetch.",
                    locator,
                )
                return 0

        helper = SecretManagerHelper()
        raw = helper._fetch_raw(target_secrets_list)

        injected_count = 0
        for key, value in raw.items():
            if value:
                os.environ[key] = value
                injected_count += 1

        logger.info("Injected %d secrets into environment variables.", injected_count)
        if target_secrets_list is None:
            _loaded_containers.add(os.getenv("SECRET_NAME_LOCATOR", ""))
        return injected_count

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
