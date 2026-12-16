"""OAuth resource-server checks for the MCP endpoint.

Two kinds of host send tokens here:

- Direct OAuth: the host signs the user in to the dedicated Dex MCP
  authorization server (Codex, MCP Inspector).
- Cross App Access (XAA): a gateway such as LiteLLM redeems an ID-JAG at the
  Dex resource authorization server, so the user sees no Dex sign-in.

Both arrive as Okta access tokens. Each accepted issuer has its own keys,
audiences and allowed client IDs. The token is never forwarded downstream: it
only establishes who the caller is (see ``app.mcp.caller``).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import jwt
from jwt import PyJWKClient
from mcp.server.auth.provider import AccessToken
from observability import emit_counter, get_logger

if TYPE_CHECKING:
    from app.core.config import Settings

logger = get_logger(__name__)

_METRIC_NAMESPACE = "OktaOne/MCP"
_REQUIRED_CLAIMS = ["exp", "iat", "iss", "aud", "uid"]


@dataclass(frozen=True)
class TrustedIssuer:
    """An authorization server whose tokens the MCP endpoint accepts.

    ``client_ids`` is the allowlist for the token's ``cid``. For XAA it holds
    the resource-side client that redeemed the ID-JAG, not the gateway's own
    client.
    """

    name: str
    issuer: str
    audiences: tuple[str, ...]
    client_ids: frozenset[str]
    jwks_uri: str


def _jwks_uri(issuer: str, override: str) -> str:
    return override or f"{issuer.rstrip('/')}/v1/keys"


def trusted_issuers(settings: Settings) -> list[TrustedIssuer]:
    """The issuers from settings, XAA first. Call ``missing_mcp_auth_settings`` before."""
    issuers: list[TrustedIssuer] = []
    if settings.mcp_xaa_enabled:
        issuers.append(
            TrustedIssuer(
                name="xaa",
                issuer=settings.mcp_xaa_issuer,
                audiences=(settings.mcp_xaa_audience,),
                client_ids=frozenset(settings.mcp_xaa_client_ids),
                jwks_uri=_jwks_uri(settings.mcp_xaa_issuer, settings.mcp_xaa_jwks_uri),
            )
        )
    if settings.mcp_oauth_issuer:
        issuers.append(
            TrustedIssuer(
                name="oauth",
                issuer=settings.mcp_oauth_issuer,
                audiences=(settings.mcp_oauth_audience,),
                client_ids=frozenset(settings.mcp_oauth_client_ids),
                jwks_uri=_jwks_uri(settings.mcp_oauth_issuer, ""),
            )
        )
    return issuers


def missing_mcp_auth_settings(settings: Settings) -> list[str]:
    """Names of the MCP auth settings that must be set but are empty.

    A half-configured issuer fails at start-up, so the service never runs with
    an issuer that accepts any client.
    """
    required = ["mcp_oauth_scope", "mcp_public_base_url"]
    if settings.mcp_xaa_enabled:
        required += ["mcp_xaa_issuer", "mcp_xaa_audience", "mcp_xaa_client_ids"]
    if settings.mcp_oauth_issuer or not settings.mcp_xaa_enabled:
        required += ["mcp_oauth_issuer", "mcp_oauth_audience", "mcp_oauth_client_ids"]
    return [name.upper() for name in required if not getattr(settings, name)]


def _scopes(claims: dict[str, Any]) -> list[str]:
    # Okta puts scopes in ``scp`` as a list; RFC 9068 uses a space-separated ``scope``.
    raw = claims.get("scp", claims.get("scope", []))
    if isinstance(raw, str):
        return raw.split()
    if isinstance(raw, list):
        return [str(scope) for scope in raw]
    return []


class _Rejected(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class OktaJwtVerifier:
    """Verify Okta access tokens from a fixed list of issuers.

    Implements the SDK's ``TokenVerifier`` protocol. Any failure returns
    ``None``, which the SDK turns into a ``401`` with a ``WWW-Authenticate``
    challenge, so the reason is logged here and never sent to the caller.
    """

    def __init__(self, *, issuers: list[TrustedIssuer], required_scope: str) -> None:
        if not issuers:
            raise ValueError("At least one trusted issuer is required")
        self._issuers = issuers
        self._required_scope = required_scope
        self._jwks = {
            entry.jwks_uri: PyJWKClient(entry.jwks_uri, cache_jwk_set=True, lifespan=3600)
            for entry in issuers
        }

    async def verify_token(self, token: str) -> AccessToken | None:
        """Return the verified token, or ``None`` when it must be refused."""
        try:
            entry, claims = await self._verify(token)
        except _Rejected as exc:
            logger.info("MCP token rejected", reason=exc.reason)
            emit_counter(
                "AuthFailure", dimensions={"reason": exc.reason}, namespace=_METRIC_NAMESPACE
            )
            return None

        return AccessToken(
            token=token,
            client_id=str(claims["cid"]),
            scopes=_scopes(claims),
            expires_at=int(claims["exp"]),
            resource=str(claims["aud"]) if isinstance(claims["aud"], str) else entry.audiences[0],
            # ``uid`` is the Okta user id (00u...), the same key as the web login's
            # user record. ``sub`` can be the login email, so it is not used.
            subject=str(claims["uid"]),
            claims={
                "iss": claims.get("iss"),
                "cid": claims.get("cid"),
                "via": entry.name,
                # Okta custom AS tokens carry the login email in ``sub``.
                "email": claims.get("sub") if "@" in str(claims.get("sub", "")) else "",
            },
        )

    async def _verify(self, token: str) -> tuple[TrustedIssuer, dict[str, Any]]:
        try:
            unverified = jwt.decode(token, options={"verify_signature": False})
        except jwt.PyJWTError as exc:
            raise _Rejected(type(exc).__name__) from exc

        # The unverified ``iss`` only selects an entry from the fixed list. It
        # never becomes a URL to fetch keys from.
        candidates = [e for e in self._issuers if e.issuer == unverified.get("iss")]
        if not candidates:
            raise _Rejected("unknown_issuer")

        reason = "unknown_issuer"
        for entry in candidates:
            try:
                claims = await self._decode(token, entry)
            except _Rejected as exc:
                reason = exc.reason
                continue
            if claims.get("cid") not in entry.client_ids:
                reason = "client_not_allowed"
                continue
            if self._required_scope not in _scopes(claims):
                reason = "missing_scope"
                continue
            if not isinstance(claims["uid"], str) or not claims["uid"].strip():
                reason = "invalid_uid"
                continue
            return entry, claims
        raise _Rejected(reason)

    async def _decode(self, token: str, entry: TrustedIssuer) -> dict[str, Any]:
        try:
            # A JWKS cache miss is a blocking HTTP fetch; keep it off the event loop.
            signing_key = await asyncio.to_thread(
                self._jwks[entry.jwks_uri].get_signing_key_from_jwt, token
            )
            claims: dict[str, Any] = jwt.decode(
                token,
                key=signing_key.key,
                algorithms=["RS256"],
                audience=list(entry.audiences),
                issuer=entry.issuer,
                options={"require": _REQUIRED_CLAIMS},
            )
        except jwt.PyJWTError as exc:
            raise _Rejected(
                "jwks_unreachable"
                if isinstance(exc, jwt.exceptions.PyJWKClientConnectionError)
                else type(exc).__name__
            ) from exc
        return claims
