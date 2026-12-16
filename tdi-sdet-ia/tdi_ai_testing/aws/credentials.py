"""Load test-user credentials from AWS Secrets Manager without touching os.environ.

Why not ``SecretManagerHelper.load_secrets_to_env``: that copies *every* key of the
secret into ``os.environ`` (overwriting values such as ``BASE_URL``), and its
constructor raises on a bad ``AWS_PROFILE``. Tests just need a few values back.

    from tdi_ai_testing.aws.credentials import load_test_credentials, project_secret_name

    creds = load_test_credentials(project_secret_name("Okta_One", "uat"))
    creds["TEST_USER_EMAIL"], creds["TEST_USER_PASSWORD"]

Env vars (names only): ``AWS_REGION`` / ``AWS_DEFAULT_REGION`` (default us-west-2),
``AwsSSOProfileName`` / ``AWS_PROFILE``.

Inside the sbx0 sandbox (``SBX0=1``) ``~/.aws`` is not readable and direct AWS traffic is
blocked. The e2e nono profile adds a Secrets Manager credential route that nono signs on
the host; the sandbox reaches it through a local URL in ``AWS_SM_USW2_BASE_URL`` (override
the variable name with ``TDI_SECRETS_ENDPOINT_ENV``). The client then uses placeholder keys
and that endpoint.
"""

from __future__ import annotations

import json
import os
from typing import Iterable

import boto3

from tdi_ai_testing.sandbox import SANDBOX_AWS_PLACEHOLDER, in_sandbox

DEFAULT_KEYS = ("TEST_USER_EMAIL", "TEST_USER_PASSWORD")
DEFAULT_SANDBOX_ENDPOINT_ENV = "AWS_SM_USW2_BASE_URL"


class CredentialsUnavailable(RuntimeError):
    """The secret could not be read (no AWS session, no access, missing keys...).

    The message says why and how to fix it, without any secret values.
    Fixtures turn this into a pytest skip.
    """


def project_secret_name(project: str, env: str) -> str:
    """The TDI naming convention, e.g. ("Okta_One", "uat") -> "Okta_One_UAT_Credentials"."""
    return f"{project}_{env.upper()}_Credentials"


def _region(region: str | None) -> str:
    return region or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-west-2"


def secrets_client(region: str | None = None):
    """A Secrets Manager client for the current environment (host or sandbox)."""
    if in_sandbox():
        endpoint_var = os.environ.get("TDI_SECRETS_ENDPOINT_ENV") or DEFAULT_SANDBOX_ENDPOINT_ENV
        endpoint = os.environ.get(endpoint_var)
        if not endpoint:
            raise CredentialsUnavailable(
                f"inside the sbx0 sandbox but {endpoint_var} is not set: start the session with the e2e "
                "profile (sbx0 --extends e2e claude) after `aws sso login` on the host"
            )
        return boto3.client(
            "secretsmanager",
            region_name=_region(region),
            endpoint_url=endpoint,
            aws_access_key_id=SANDBOX_AWS_PLACEHOLDER,
            aws_secret_access_key=SANDBOX_AWS_PLACEHOLDER,
        )
    profile = os.environ.get("AwsSSOProfileName") or os.environ.get("AWS_PROFILE") or None
    session = boto3.Session(profile_name=profile) if profile else boto3.Session()
    return session.client("secretsmanager", region_name=_region(region))


def load_test_credentials(
    secret_name: str,
    keys: Iterable[str] = DEFAULT_KEYS,
    *,
    region: str | None = None,
    client=None,
) -> dict[str, str]:
    """Return ``{key: value}`` for the requested keys of a JSON secret. Never writes os.environ.

    Raises CredentialsUnavailable (with a fix hint, never a value) if the secret can't be
    read or a requested key is missing or empty.
    """
    keys = list(keys)
    try:
        client = client or secrets_client(region)
        raw = client.get_secret_value(SecretId=secret_name)["SecretString"]
    except CredentialsUnavailable:
        raise
    except Exception as exc:  # botocore raises many types (ProfileNotFound, NoCredentials, ClientError, SSO token errors)
        hint = ("inside the sbx0 sandbox: start the session with the e2e profile (sbx0 --extends e2e claude) "
                "after `aws sso login` on the host" if in_sandbox()
                else "run `aws sso login --profile okta-bt-ia-devprod-cicd` and set AWS_PROFILE")
        raise CredentialsUnavailable(
            f"cannot read secret {secret_name!r}: {type(exc).__name__}: {str(exc)[:200]} ({hint})"
        ) from exc
    try:
        data = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise CredentialsUnavailable(f"secret {secret_name!r} is not a JSON object") from exc
    if not isinstance(data, dict):
        raise CredentialsUnavailable(f"secret {secret_name!r} is not a JSON object")
    missing = [k for k in keys if not data.get(k)]
    if missing:
        raise CredentialsUnavailable(f"secret {secret_name!r} has no value for: {', '.join(missing)}")
    return {k: data[k] for k in keys}
