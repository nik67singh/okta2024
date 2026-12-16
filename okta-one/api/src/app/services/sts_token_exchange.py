"""OAuth STS (token-exchange) service.

Replaces the Auth0 Token Vault + XAA chain (Steps 1–9) with a single
OAuth STS token exchange request per connector.  No Auth0 dependency.

Per-connector flow:
  1. Build a short-lived JWT client assertion signed with the agent's private key.
  2. POST /oauth2/v1/token with grant_type=token-exchange + resource indicator.
       → Success (200):              ``access_token`` for the target app ready to use.
       → interaction_required (400): User must consent at the target app first.
       → Other error:                Something is misconfigured or the token is bad.
  3. (User-initiated only) User visits ``interaction_uri`` to consent at the app.
  4. Retry step 2 — Okta now issues the ``access_token`` directly.

Design decisions:
  - ``STSResult`` is a plain dataclass (no exceptions for flow control).
  - ``build_client_assertion`` is a module-level function so it can be tested
    and called independently.
  - Private key loading is cached (``lru_cache``) — the JWK bytes don't change
    at runtime and RSA key parsing is expensive.
  - ``exchange_all`` fires all connectors concurrently via ``asyncio.gather``.
    A failure in one connector never cancels the others.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Optional

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
from observability import get_logger

if TYPE_CHECKING:
    from app.core.config import Settings
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

logger = get_logger(__name__)

# ── OAuth STS URNs ────────────────────────────────────────────────────────────
_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:token-exchange"
_REQUESTED_TOKEN_TYPE = "urn:okta:params:oauth:token-type:oauth-sts"
_SUBJECT_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:id_token"
ACCESS_TOKEN_SUBJECT_TYPE = "urn:ietf:params:oauth:token-type:access_token"  # noqa: S105 - a URN, not a secret
_CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"

# Client assertion TTL — 5 minutes (short-lived per RFC 7523)
_ASSERTION_TTL_SECONDS = 300

# ConnectorStatus.error value for a connector that needs user consent.
STS_CONSENT_REQUIRED = "consent_required"


# ── Result type ───────────────────────────────────────────────────────────────


@dataclass
class STSResult:
    """Outcome of a single OAuth STS token exchange attempt.

    Exactly one of the following will be true:
      - ``succeeded``           — ``token`` is set; the app token is ready.
      - ``interaction_required`` — user must visit ``interaction_uri`` to consent.
      - ``error`` is set        — unexpected failure; safe to log and surface.
    """

    token: Optional[str] = None
    """Access token for the target app.  Set on success."""

    interaction_required: bool = False
    """True when the user must consent at the target app before a token can be issued."""

    interaction_uri: Optional[str] = None
    """URL the user must visit to grant consent.  Set when ``interaction_required=True``."""

    data_handle: Optional[str] = None
    """Opaque handle returned by Okta alongside ``interaction_uri``."""

    error: Optional[str] = None
    """Human-readable error message for unexpected failures."""

    @property
    def succeeded(self) -> bool:
        """True when an ``access_token`` was obtained."""
        return self.token is not None


@dataclass(frozen=True)
class STSClient:
    """OAuth client that authenticates a connector STS exchange.

    ``None`` in place of an ``STSClient`` means the legacy connector principal
    (``OKTA_PRINCIPAL_ID`` / ``OKTA_PRIVATE_JWK``). Okta only accepts an ID
    token ``subject_token`` minted for the requesting client, so the caller
    must pair a non-default client with that client's own ID token.
    """

    client_id: str
    jwk: dict[str, Any]
    # An XAA caller's subject is an access token, not an ID token.
    subject_token_type: str = _SUBJECT_TOKEN_TYPE


# ── Private key caching ───────────────────────────────────────────────────────


@lru_cache(maxsize=4)
def _load_private_key(jwk_json: str) -> RSAPrivateKey:
    """Parse a JWK JSON string into an RSA private key object (result cached).

    The cache key is the serialised JWK string so different keys are cached
    separately.  The cache size of 4 is intentionally small — at most one key
    is expected per process.
    """
    return RSAAlgorithm.from_jwk(jwk_json)


# ── Client assertion ──────────────────────────────────────────────────────────


def sign_client_assertion(
    client_id: str,
    jwk: dict,
    token_endpoint: str,
) -> str:
    """Build a short-lived private-key JWT for an arbitrary Okta client.

    Connector STS and AI Agent Directory delegation use different client IDs
    and signing keys but the same RFC 7523 authentication shape.
    """
    now = int(time.time())
    payload = {
        "iss": client_id,
        "sub": client_id,
        "aud": token_endpoint,
        "iat": now,
        "exp": now + _ASSERTION_TTL_SECONDS,
        "jti": str(uuid.uuid4()),
    }

    if not jwk or "kty" not in jwk:
        raise RuntimeError("Private JWK is not configured or invalid")

    try:
        private_key = _load_private_key(json.dumps(jwk, sort_keys=True))
    except Exception as exc:
        raise RuntimeError(f"Failed to load private JWK: {exc}") from exc

    try:
        return jwt.encode(
            payload,
            private_key,
            algorithm="RS256",
            headers={"kid": jwk.get("kid"), "alg": "RS256"},
        )
    except Exception as exc:
        raise RuntimeError(f"Failed to sign client assertion JWT: {exc}") from exc


def build_client_assertion(settings: Settings) -> str:
    """Build a short-lived signed JWT to authenticate this service to Okta.

    This authenticates the **API server itself** (the workload) — not the end
    user.  The end user's identity is carried separately via the ``subject_token``
    (the Okta ID token) in the STS exchange request.

    The JWT is signed with the service's private JWK and verifiable by Okta
    against the public key registered on the workload principal
    (``OKTA_PRINCIPAL_ID``).

    Claims follow RFC 7523 §3 (JWT Profile for OAuth Client Authentication):
      iss / sub  — this service's Okta principal ID (``okta_principal_id``)
      aud        — Okta org-level token endpoint
      iat / exp  — now / now + 5 minutes
      jti        — UUID (replay protection)

    Args:
        settings: Application settings (needs ``okta_domain``,
            ``okta_principal_id``, ``okta_private_jwk``).

    Returns:
        A signed JWT string.

    Raises:
        RuntimeError: If the private JWK is missing, malformed, or signing fails.
    """
    token_endpoint = f"{settings.okta_domain}/oauth2/v1/token"
    try:
        return sign_client_assertion(
            settings.okta_principal_id,
            settings.okta_private_jwk,
            token_endpoint,
        )
    except RuntimeError as exc:
        logger.error("Failed to build connector client assertion", error=str(exc))
        raise


# ── Single-connector exchange ─────────────────────────────────────────────────


async def exchange(
    id_token: str,
    resource_indicator: str,
    settings: Settings,
    *,
    client: Optional[STSClient] = None,
) -> STSResult:
    """Perform one OAuth STS token exchange for a single resource indicator.

    This function never raises — all outcomes are encoded in ``STSResult``.

    Args:
        id_token: The Okta ID token obtained during OIDC login.
        resource_indicator: The Okta resource indicator identifying the target
            app (configured in the Okta admin under Managed Connections).
        settings: Application settings.
        client: Client to authenticate as. Defaults to the legacy connector
            principal.

    Returns:
        An ``STSResult`` describing the outcome.  See the class docstring for
        the three possible states.
    """
    token_endpoint = f"{settings.okta_domain}/oauth2/v1/token"

    try:
        if client is None:
            client_assertion = build_client_assertion(settings)
        else:
            client_assertion = sign_client_assertion(client.client_id, client.jwk, token_endpoint)
    except RuntimeError as exc:
        logger.error("Client assertion failed, aborting STS exchange", resource=resource_indicator[:60], error=str(exc))
        return STSResult(error=f"Client assertion error: {exc}")

    request_data = {
        "grant_type": _GRANT_TYPE,
        "requested_token_type": _REQUESTED_TOKEN_TYPE,
        "subject_token": id_token,
        "subject_token_type": client.subject_token_type if client else _SUBJECT_TOKEN_TYPE,
        "client_assertion_type": _CLIENT_ASSERTION_TYPE,
        "client_assertion": client_assertion,
        "resource": resource_indicator,
    }

    try:
        async with httpx.AsyncClient(timeout=15) as http:
            resp = await http.post(
                token_endpoint,
                data=request_data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
    except httpx.RequestError as exc:
        logger.error("Network error during STS exchange", resource=resource_indicator[:60], error=str(exc))
        return STSResult(error=f"Network error during STS exchange: {exc}")

    try:
        body: dict = resp.json()
    except Exception as exc:
        logger.error(
            "STS response is not valid JSON",
            resource=resource_indicator[:60],
            status=resp.status_code,
            body_preview=resp.text[:200],
            error=str(exc),
        )
        return STSResult(error=f"Invalid JSON response from Okta (HTTP {resp.status_code})")

    logger.debug(
        "STS raw response received",
        resource=resource_indicator[:60],
        status=resp.status_code,
    )

    # ── Success path ─────────────────────────────────────────────────────
    if resp.status_code == 200:
        token = body.get("access_token")
        if not token:
            logger.error(
                "STS exchange returned HTTP 200 but no access_token",
                resource=resource_indicator[:60],
            )
            return STSResult(error="STS exchange succeeded but returned no access_token")
        return STSResult(token=token)

    # ── Consent needed (first time per user per connector) ───────────────
    if body.get("error") == "interaction_required":
        interaction_uri = body.get("interaction_uri")
        data_handle = body.get("data_handle")
        # The interaction_uri is stored in the session and later rendered as a
        # clickable consent link. Drop anything that isn't an http(s) URL so a
        # malicious/malformed value (e.g. javascript:) can never become XSS.
        if interaction_uri and not interaction_uri.lower().startswith(("http://", "https://")):
            logger.warning(
                "STS returned interaction_uri with unsafe scheme; dropping",
                resource=resource_indicator[:60],
            )
            interaction_uri = None
        logger.info(
            "STS exchange requires user consent",
            resource=resource_indicator[:60],
            has_interaction_uri=bool(interaction_uri),
        )
        return STSResult(
            interaction_required=True,
            interaction_uri=interaction_uri,
            data_handle=data_handle,
        )

    # ── Unexpected error ─────────────────────────────────────────────────
    error_code = body.get("error", "unknown_error")
    error_desc = body.get("error_description", "No description provided")
    logger.error(
        "STS exchange failed",
        resource=resource_indicator[:60],
        status=resp.status_code,
        error=error_code,
        description=error_desc,
    )
    return STSResult(error=f"{error_code}: {error_desc}")


# ── Multi-connector exchange ──────────────────────────────────────────────────


async def exchange_all(
    id_token: str,
    connector_resource_map: dict[str, str],
    settings: Settings,
    *,
    client: Optional[STSClient] = None,
) -> dict[str, STSResult]:
    """Attempt STS exchange concurrently for all connectors.

    Connectors with an empty ``resource_indicator`` are skipped (they return
    a result with ``error="No resource indicator configured"``).

    A failure in one connector is isolated — it never cancels the others.

    Args:
        id_token: The Okta ID token.
        connector_resource_map: Mapping of ``connector_id → resource_indicator``.
        settings: Application settings.
        client: Client to authenticate as (see ``exchange``).

    Returns:
        Mapping of ``connector_id → STSResult``.
    """

    async def _try_one(connector_id: str, resource_indicator: str) -> tuple[str, STSResult]:
        if not resource_indicator:
            logger.debug("Skipping STS exchange — no resource indicator configured", connector=connector_id)
            return connector_id, STSResult(error="No resource indicator configured")
        result = await exchange(id_token, resource_indicator, settings, client=client)
        return connector_id, result

    pairs = await asyncio.gather(
        *[_try_one(cid, ri) for cid, ri in connector_resource_map.items()],
        return_exceptions=False,
    )
    return dict(pairs)


# ── High-level orchestration ──────────────────────────────────────────────
#
# Everything below wraps ``exchange_all`` with the post-processing steps we
# always want together: probe each connector's token for liveness, stash the
# tokens in the TokenStore under a fresh ref_id, and assemble a
# ``ConnectorStatus`` per connector for the session. Callers get a single
# await to complete the whole "STS ritual" rather than open-coding it.


async def run_sts_exchange(
    id_token: str,
    user: dict,
    registry,  # ConnectorRegistry — left untyped to avoid a forward import
    token_store,  # TokenStore — same reason
    settings: Settings,
    *,
    client: Optional[STSClient] = None,
) -> tuple[dict, str, dict]:
    """Attempt STS exchange for all registered connectors and persist results.

    This is the shared implementation used by:
      - ``routers.auth.auth_callback`` — at login, to set up the initial
        per-connector access tokens.
      - ``services.session.refresh_ref_id_if_stale`` — proactively refreshing
        the ref_id before handing it off to the LangGraph agent.

    Connectors that need user consent are marked with
    ``ConnectorStatus(connected=False, error="consent_required")`` rather
    than raising — consent is user-initiated.

    Returns
    -------
    (connector_statuses, token_ref_id, interaction_uris):
        - connector_statuses: dict[connector_id → ConnectorStatus]
        - token_ref_id: UUID string; empty string if no tokens were obtained
        - interaction_uris: dict[connector_id → consent URI] for connectors
          that require user interaction.
    """
    # Local imports to avoid adding module-level deps to this file, which
    # would create an import cycle with services.session (imports us).
    from app.connectors.base import ConnectorStatus

    connector_resource_map = {c.id: c.resource_indicator for c in registry}

    sts_results = await exchange_all(id_token, connector_resource_map, settings, client=client)

    connector_statuses: dict = {}
    app_tokens: dict[str, str] = {}
    interaction_uris: dict[str, str] = {}

    for connector in registry:
        result = sts_results.get(connector.id)
        if result is None:
            connector_statuses[connector.id] = ConnectorStatus(
                connected=False, error="No STS result",
            )
            continue

        if result.succeeded:
            try:
                status = await connector.test_token(result.token)
            except Exception as exc:
                logger.error(
                    "test_token raised unexpectedly",
                    connector=connector.id,
                    error=str(exc),
                )
                status = ConnectorStatus(connected=False, error=f"Token test failed: {exc}")
            connector_statuses[connector.id] = status
            if result.token:
                app_tokens[connector.id] = result.token
        elif result.interaction_required:
            connector_statuses[connector.id] = ConnectorStatus(
                connected=False, error=STS_CONSENT_REQUIRED,
            )
            if result.interaction_uri:
                interaction_uris[connector.id] = result.interaction_uri
        else:
            connector_statuses[connector.id] = ConnectorStatus(
                connected=False, error=result.error or "Unknown STS error",
            )

    user_sub = user.get("sub", "")
    token_ref_id = token_store.store_tokens(app_tokens, user_sub) if app_tokens else ""

    connected = sum(1 for s in connector_statuses.values() if s.connected)
    logger.info(
        "STS exchange complete for all connectors",
        connected=connected,
        total=len(connector_statuses),
    )

    return connector_statuses, token_ref_id, interaction_uris
