"""
Auth0 client credentials helper for v4 deployment endpoints.

Usage
-----
From LangGraph SDK tests (get_client):
    from tdi_ai_testing.auth import get_auth_headers
    url = os.environ["DEPLOYMENT_API_URL"]
    headers = get_auth_headers(endpoint=url)
    client = get_client(url=url, headers=headers) if headers else get_client(url=url)

From requests-based tests (_invoke_live_agent_answer):
    from tdi_ai_testing.auth import get_auth_headers
    auth = get_auth_headers(endpoint=endpoint)
    headers = {"Content-Type": "application/json", **auth}

Credential resolution order
---------------------------
1. AUTH0_SECRET_NAME (AWS Secrets Manager secret) — preferred, no secrets in .env
      Secret keys used: AUTH0_CLIENT_ID, AUTH0_CLIENT_SECRET, AUTH0_DOMAIN (or AUTH0_TOKEN_URL), AUTH0_AUDIENCE
      Profile used:     AUTH0_AWS_PROFILE (falls back to AWS_PROFILE / default chain)

      Expected secret JSON shape:
      {
          "AUTH0_CLIENT_ID":     "<Auth0 client ID>",
          "AUTH0_CLIENT_SECRET": "<Auth0 client secret>",
          "AUTH0_DOMAIN":  "<Auth0 domain, e.g. https://example.us.auth0.com>",
          "AUTH0_AUDIENCE":      "<API audience, e.g. https://api.example.com>"
      }
      Alternatively use "AUTH0_TOKEN_URL" instead of "AUTH0_DOMAIN" to supply the full URL.

2. Individual env vars — fallback (used only when AUTH0_SECRET_NAME is not set)
      AUTH0_CLIENT_ID, AUTH0_CLIENT_SECRET, AUTH0_TOKEN_URL (or AUTH0_DOMAIN), AUTH0_AUDIENCE

Only AUTH0_SECRET_NAME + AUTH0_AWS_PROFILE need to appear in .env — all
sensitive credentials live exclusively in AWS Secrets Manager.
"""

from __future__ import annotations

import logging
import os
import time

import requests as _requests

logger = logging.getLogger(__name__)

# Module-level token cache — shared across the test session to avoid repeated token exchanges
_token_cache: dict = {"token": None, "expires_at": 0.0}
_credentials_cache: dict = {}


def _fetch_auth0_credentials() -> dict:
    """Resolve the full Auth0 credential bundle from Secrets Manager or env vars.

    Returns
    -------
    dict with keys: client_id, client_secret, token_url, audience
    """
    if _credentials_cache:
        return dict(_credentials_cache)

    creds: dict = {"client_id": "", "client_secret": "", "token_url": "", "audience": ""}

    secret_name = os.getenv("AUTH0_SECRET_NAME", "")
    if secret_name:
        from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

        profile = os.getenv("AUTH0_AWS_PROFILE") or os.getenv("AWS_PROFILE")
        overrides = {"AwsSSOProfileName": profile} if profile else {}
        helper = SecretManagerHelper(overrides=overrides)
        secrets = helper.fetch_secrets([secret_name])

        creds["client_id"]     = secrets.get("AUTH0_CLIENT_ID", "")
        creds["client_secret"] = secrets.get("AUTH0_CLIENT_SECRET", "")
        creds["audience"]      = secrets.get("AUTH0_AUDIENCE", "")

        # Support both explicit AUTH0_TOKEN_URL and AUTH0_DOMAIN shorthand.
        # AUTH0_DOMAIN may be a bare hostname ("example.us.auth0.com") or include
        # the scheme ("https://example.us.auth0.com") — both are handled.
        token_url = secrets.get("AUTH0_TOKEN_URL", "")
        domain    = secrets.get("AUTH0_DOMAIN", "").rstrip("/")
        if not token_url and domain:
            base = domain if domain.startswith("http") else f"https://{domain}"
            token_url = f"{base}/oauth/token"
        creds["token_url"] = token_url

        if creds["client_id"] and creds["client_secret"]:
            logger.info("Auth0 credentials loaded from Secrets Manager secret '%s'", secret_name)
        else:
            logger.warning(
                "Secret '%s' did not contain 'AUTH0_CLIENT_ID'/'AUTH0_CLIENT_SECRET' — "
                "falling back to env vars.", secret_name
            )

    # Env var fallback for any field not supplied by the secret
    if not creds["client_id"]:
        creds["client_id"]     = os.getenv("AUTH0_CLIENT_ID", "")
    if not creds["client_secret"]:
        creds["client_secret"] = os.getenv("AUTH0_CLIENT_SECRET", "")
    if not creds["token_url"]:
        domain = os.getenv("AUTH0_DOMAIN", "").rstrip("/")
        if domain:
            base = domain if domain.startswith("http") else f"https://{domain}"
            domain_derived = f"{base}/oauth/token"
        else:
            domain_derived = ""
        creds["token_url"] = os.getenv("AUTH0_TOKEN_URL", "") or domain_derived
    if not creds["audience"]:
        creds["audience"] = os.getenv("AUTH0_AUDIENCE", "")

    _credentials_cache.update(creds)
    return creds


def get_bearer_token() -> str:
    """Exchange Auth0 client credentials for a Bearer access token.

    The token is cached for the duration of its validity (minus a 60-second
    buffer) so repeated calls within a test session hit the cache rather than
    Auth0.

    Returns
    -------
    str
        The raw access token string (without the "Bearer " prefix).

    Raises
    ------
    ValueError
        When required credentials or token URL are missing.
    requests.HTTPError
        When the Auth0 token exchange fails.
    """
    global _token_cache

    # Return cached token if still valid
    if _token_cache["token"] and time.time() < _token_cache["expires_at"]:
        logger.debug(
            "Using cached Auth0 bearer token (expires in %.0fs)",
            _token_cache["expires_at"] - time.time(),
        )
        return _token_cache["token"]

    creds = _fetch_auth0_credentials()
    token_url  = creds["token_url"]
    audience   = creds["audience"]
    client_id  = creds["client_id"]
    client_secret = creds["client_secret"]

    if not token_url:
        raise ValueError(
            "Auth0 token URL not found. Add 'AUTH0_DOMAIN', 'domain', or 'token_url' to the "
            "Secrets Manager secret, or set AUTH0_TOKEN_URL / AUTH0_DOMAIN as env vars."
        )

    if not all([client_id, client_secret]):
        raise ValueError(
            "Auth0 credentials not found. Set AUTH0_SECRET_NAME (Secrets Manager) "
            "or AUTH0_CLIENT_ID + AUTH0_CLIENT_SECRET env vars."
        )

    payload: dict = {
        "grant_type":    "client_credentials",
        "client_id":     client_id,
        "client_secret": client_secret,
    }
    if audience:
        payload["audience"] = audience

    logger.info("Exchanging Auth0 client credentials for bearer token via %s", token_url)
    resp = _requests.post(token_url, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    token      = data["access_token"]
    expires_in = int(data.get("expires_in", 3600))

    _token_cache = {
        "token":      token,
        "expires_at": time.time() + expires_in - 60,  # 60-second buffer before expiry
    }

    logger.info("Auth0 bearer token obtained (expires in %ds)", expires_in)
    return token


def is_v4_endpoint(endpoint: str) -> bool:
    """Return True when *endpoint* is a v4 deployment URL.

    Detection is based on the ``-v4-`` path segment that distinguishes
    v4 deployments from v3 (``-v3-``).  The check is intentionally
    conservative: an unrecognised URL is treated as v3 so the safer
    x-api-key branch is used by default.
    """
    return "-v4-" in endpoint


def get_auth_headers(endpoint: str | None = None) -> dict[str, str]:
    """Return an ``Authorization: Bearer <token>`` header dict.

    When *endpoint* is supplied the function uses the URL itself to decide
    whether Bearer auth is required:
    - v4 endpoint (``-v4-`` in path) + any Auth0 config present → Bearer token
    - v3 endpoint or unrecognised URL                           → ``{}`` (x-api-key fallback)

    Auth0 is considered configured when any of the following env vars is set:
    AUTH0_SECRET_NAME, AUTH0_TOKEN_URL, or AUTH0_DOMAIN.

    When *endpoint* is ``None`` (backward compat) the same trigger check applies.
    """
    if not any([os.getenv("AUTH0_SECRET_NAME"), os.getenv("AUTH0_TOKEN_URL"), os.getenv("AUTH0_DOMAIN")]):
        return {}
    if endpoint is not None and not is_v4_endpoint(endpoint):
        return {}
    return {"Authorization": f"Bearer {get_bearer_token()}"}
