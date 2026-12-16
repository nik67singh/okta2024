"""AWS Secrets Manager loader.

Fetches a JSON secret at startup and injects each key-value pair into
os.environ so pydantic-settings picks them up transparently.

Usage (automatic — triggered by get_settings() when AWS_SECRET_NAME is set):
    AWS_SECRET_NAME=okta-one-api/production/secrets
    AWS_REGION=us-west-2

The secret in Secrets Manager must be a flat JSON object where each key
matches an environment variable name, e.g.:
    {
        "OKTA_CLIENT_ID": "0oaXXX",
        "OKTA_CLIENT_SECRET": "XXX",
        "OKTA_PRINCIPAL_ID": "wlpXXX",
        "OKTA_PRIVATE_JWK": "{\"kty\":\"RSA\",...}",
        "SESSION_SECRET": "independent-cookie-signing-secret",
        "TOKEN_SECRET": "Fernet.generate_key() output",
        "REDIS_PASSWORD": "XXX"
    }

    ``SESSION_SECRET`` signs browser cookies only. ``TOKEN_SECRET`` is an
    independently generated Fernet key that encrypts stored OAuth tokens.

Local dev: leave AWS_SECRET_NAME unset — secrets are read from .env.local
as normal and this module is never called.
"""

from __future__ import annotations

import json
import logging
import os

logger = logging.getLogger(__name__)


def load_aws_secrets(secret_name: str, region: str) -> None:
    """Fetch a JSON secret from AWS Secrets Manager and inject into os.environ.

    Existing env vars are never overwritten — explicit env vars always win.
    Raises RuntimeError on any failure so the app refuses to start with
    missing secrets rather than running in a broken state.
    """
    try:
        import boto3
        from botocore.exceptions import ClientError
    except ImportError as exc:
        raise RuntimeError(
            "boto3 is required to load secrets from AWS Secrets Manager. "
            "Add boto3 to your dependencies."
        ) from exc

    try:
        client = boto3.client("secretsmanager", region_name=region)
        response = client.get_secret_value(SecretId=secret_name)
    except ClientError as exc:
        raise RuntimeError(
            f"Failed to fetch secret '{secret_name}' from AWS Secrets Manager: {exc}"
        ) from exc

    secret_string = response.get("SecretString")
    if not secret_string:
        raise RuntimeError(
            f"Secret '{secret_name}' exists but has no SecretString value."
        )

    try:
        secrets: dict = json.loads(secret_string)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Secret '{secret_name}' is not valid JSON: {exc}"
        ) from exc

    injected = 0
    for key, value in secrets.items():
        if key not in os.environ:
            os.environ[key] = str(value)
            injected += 1

    logger.info(
        "Loaded secrets from AWS Secrets Manager",
        secret_name=secret_name,
        region=region,
        total=len(secrets),
        injected=injected,
        skipped=len(secrets) - injected,
    )
