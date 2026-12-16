"""Okta Authentication — OIDC login (PKCE) helpers.

Handles all Okta OIDC-side operations:
  - Authorization URL generation (with PKCE)
  - Authorization code exchange for tokens
  - ID token decoding / user info

"""

from __future__ import annotations

import base64
import hashlib
import secrets
import urllib.parse
from typing import Any, Optional

import httpx
import jwt
from jwt import PyJWKClient
from observability import emit_metric, get_logger

from app.core.config import Settings

logger = get_logger(__name__)


class OktaRefreshUnavailableError(Exception):
    """Okta could not answer a refresh-token exchange (network error, 5xx, or an
    unexpected status). The refresh token may still be valid."""


def _oauth_error(resp: httpx.Response) -> str:
    """The OAuth ``error`` code of a token-endpoint error response, or ""."""
    try:
        body = resp.json()
    except ValueError:
        return ""
    return str(body.get("error", "")) if isinstance(body, dict) else ""


def browser_bound_nonce(binding: str) -> str:
    """Nonce for a browser-bound login: SHA-256 of the secret held in the browser's cookie."""
    digest = hashlib.sha256(binding.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


class OktaAuth:
    """Okta OIDC authentication handler."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.domain = settings.okta_domain
        self.client_id = settings.okta_client_id
        self.client_secret = settings.okta_client_secret
        self.scopes = settings.okta_scopes

        # ── JWKS client for ID token signature verification ──────────────
        self._oidc_jwks_client = PyJWKClient(
            f"{settings.okta_domain}/oauth2/v1/keys",
            cache_jwk_set=True,
            lifespan=3600,
        )

    # ── PKCE helpers ──────────────────────────────────────────────────────

    def generate_auth_state(self) -> dict:
        """Generate state, nonce, and PKCE values for the auth flow."""
        code_verifier = secrets.token_urlsafe(64)
        code_challenge = hashlib.sha256(code_verifier.encode()).digest()
        code_challenge_b64 = base64.urlsafe_b64encode(code_challenge).rstrip(b"=").decode()

        return {
            "state": secrets.token_urlsafe(32),
            "nonce": secrets.token_urlsafe(32),
            "code_verifier": code_verifier,
            "code_challenge": code_challenge_b64,
        }

    def generate_browser_bound_auth_state(self) -> tuple[dict[str, Any], str]:
        """Like ``generate_auth_state`` but with a nonce derived from a browser-held secret.

        Returns ``(auth_state, binding)``. ``binding`` is never stored server-side;
        the caller hands it to the initiating browser, which must present it at the
        callback.
        """
        binding = secrets.token_urlsafe(32)
        auth_state = self.generate_auth_state()
        auth_state["nonce"] = browser_bound_nonce(binding)
        return auth_state, binding

    def get_authorization_url(
        self, auth_state: dict, redirect_uri: str, prompt: str = "login",
    ) -> str:
        """Build the Okta authorization URL.

        ``prompt="login"`` (default) always forces credential re-entry —
        prevents silent re-auth via Okta's SSO session after the user has
        explicitly logged out. ``prompt="none"`` requests a silent attempt
        that succeeds only if the browser already carries a valid Okta SSO
        session; Okta returns ``error=login_required`` (no ``code``) instead
        of a login page when it doesn't.
        """
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "scope": " ".join(self.scopes),
            "redirect_uri": redirect_uri,
            "state": auth_state["state"],
            "nonce": auth_state["nonce"],
            "code_challenge": auth_state["code_challenge"],
            "code_challenge_method": "S256",
            "prompt": prompt,
        }
        auth_endpoint = f"{self.domain}/oauth2/v1/authorize"
        return f"{auth_endpoint}?{urllib.parse.urlencode(params)}"

    # ── Token exchange (OIDC code → tokens) ───────────────────────────────

    async def exchange_code(self, code: str, code_verifier: str, redirect_uri: str) -> Optional[dict]:
        """Exchange authorization code for tokens."""
        token_endpoint = f"{self.domain}/oauth2/v1/token"
        data = {
            "grant_type": "authorization_code",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "redirect_uri": redirect_uri,
            "code": code,
            "code_verifier": code_verifier,
        }

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                token_endpoint,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

        if resp.status_code == 200:
            return resp.json()
        logger.error("Authorization code exchange failed", status=resp.status_code, body=resp.text[:200])
        return None

    async def refresh_access_token(self, refresh_token: str) -> Optional[dict]:
        """Exchange a refresh_token for a new access_token (and possibly a
        rotated refresh_token, if rotation is enabled on the Okta app).

        Returns the parsed token response dict on success, or ``None`` when
        Okta rejects the refresh token (``invalid_grant``: revoked, expired, or
        issued to another client). Callers should treat ``None`` as "re-login
        required". Raises ``OktaRefreshUnavailableError`` when Okta could not
        answer (network error, 5xx, or any other status), so a temporary
        failure is never mistaken for a dead token.
        """
        token_endpoint = f"{self.domain}/oauth2/v1/token"
        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "scope": " ".join(self.scopes),
        }

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    token_endpoint,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
        except httpx.RequestError as exc:
            logger.error("Network error during refresh_token exchange", error=str(exc))
            raise OktaRefreshUnavailableError("Okta token endpoint unreachable") from exc

        if resp.status_code == 200:
            return resp.json()

        logger.warning(
            "Refresh token exchange failed",
            status=resp.status_code,
            body=resp.text[:200],
        )
        if resp.status_code == 400 and _oauth_error(resp) == "invalid_grant":
            return None
        raise OktaRefreshUnavailableError(f"Okta token endpoint returned {resp.status_code}")

    async def revoke_token(self, token: str, token_type_hint: str) -> bool:
        """Best-effort revocation of a token at Okta (RFC 7009).

        ``token_type_hint`` should be ``"access_token"`` or ``"refresh_token"``.
        Returns True on success (or if the token was already invalid — Okta
        returns 200 either way). Returns False on network errors or unexpected
        non-2xx responses. Callers should NOT block logout on failure.
        """
        revoke_endpoint = f"{self.domain}/oauth2/v1/revoke"
        data = {
            "token": token,
            "token_type_hint": token_type_hint,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(
                    revoke_endpoint,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
        except httpx.RequestError as exc:
            logger.warning("revoke_token network error", hint=token_type_hint, error=str(exc))
            return False

        if 200 <= resp.status_code < 300:
            return True
        logger.warning(
            "revoke_token non-2xx",
            hint=token_type_hint,
            status=resp.status_code,
            body=resp.text[:200],
        )
        return False

    # ── ID token ──────────────────────────────────────────────────────────

    def decode_id_token(self, id_token: str, expected_nonce: str) -> dict:
        """Decode and verify the Okta ID token.

        Verifies:
          - Signature (via Okta JWKS public keys)
          - Issuer (must be our Okta domain)
          - Audience (must be our client_id)
          - Expiration (exp claim)
          - Nonce (replay protection — must match the value sent in the auth request)
        """
        try:
            signing_key = self._oidc_jwks_client.get_signing_key_from_jwt(id_token)
            claims = jwt.decode(
                id_token,
                key=signing_key.key,
                algorithms=["RS256"],
                issuer=self.domain,
                audience=self.client_id,
                options={"verify_exp": True},
            )
        except jwt.exceptions.PyJWTError as exc:
            logger.error("ID token verification failed", error=str(exc))
            _reason = "jwks_unreachable" if isinstance(exc, jwt.exceptions.PyJWKClientConnectionError) else "jwt_invalid"
            emit_metric("JWTValidationFailure", 1, unit="Count", dimensions={"reason": _reason, "token_type": "id_token"})
            raise ValueError(f"ID token verification failed: {exc}") from exc

        if claims.get("nonce") != expected_nonce:
            logger.error("ID token nonce mismatch — possible replay attack")
            raise ValueError("ID token nonce mismatch")

        return claims

    def _decode_unverified(self, token: str) -> dict:
        """Decode a JWT without verification (only for non-security-critical logging)."""
        return jwt.decode(token, options={"verify_signature": False})

    def get_user_info(self, id_token: str, expected_nonce: str) -> dict:
        """Extract user info from ID token.

        Data classification: Okta Restricted — Okta Data Classification and
        Handling Standard. The returned dict is Okta-derived employee personal
        information (name, email, department, manager, employee number), which
        answers "yes" to the personal-information question and is therefore
        Restricted. Downstream stores that persist or forward these attributes
        inherit the same tier.
        """
        claims = self.decode_id_token(id_token, expected_nonce)
        return {
            "sub": claims.get("sub"),
            "email": claims.get("email", ""),
            "name": claims.get("name", ""),
            "country": claims.get("country", ""),
            "state": claims.get("state", ""),
            "department": claims.get("department", ""),
            "direct_report": claims.get("direct_report", False),
            "location": claims.get("location", ""),
            "manager": claims.get("manager", ""),
            "worker_type": claims.get("workerType", ""),
            # Okta's standard employee number claim follows SCIM camelCase
            # convention. If your Okta tenant maps it under a different claim
            # name, add it to the lookup chain below.
            "employee_number": claims.get("employeeNumber", ""),
        }

    # ── Access token verification (for bearer-authenticated API calls) ─────

    def verify_access_token(self, access_token: str) -> dict:
        """Verify a JWT access token issued by this Okta org.

        Used when an external caller (e.g. an MCP server acting on behalf of a
        user) presents an Okta-issued access_token. Validates signature via
        the same JWKS we already cache for ID token verification, and checks
        standard claims.

        Returns the decoded claims dict on success.
        Raises ValueError on any verification failure.
        """
        # Access tokens from Okta's org AS set aud to the org URL itself
        # (confirmed by decoding a real token). If your tenant configures
        # a custom resource server, adjust accordingly.
        expected_audience = self.domain

        try:
            signing_key = self._oidc_jwks_client.get_signing_key_from_jwt(access_token)
            claims = jwt.decode(
                access_token,
                key=signing_key.key,
                algorithms=["RS256"],
                issuer=self.domain,
                audience=expected_audience,
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "verify_aud": True,
                    "verify_iss": True,
                    "require": ["exp", "iat", "iss", "aud", "sub", "cid"],
                },
            )
        except jwt.exceptions.PyJWTError as exc:
            logger.warning("Access token verification failed", error=str(exc))
            _reason = "jwks_unreachable" if isinstance(exc, jwt.exceptions.PyJWKClientConnectionError) else "jwt_invalid"
            emit_metric("JWTValidationFailure", 1, unit="Count", dimensions={"reason": _reason, "token_type": "access_token"})
            raise ValueError(f"Access token verification failed: {exc}") from exc

        # The org-level authorization server sets ``aud`` to the org URL for
        # EVERY app registered in the tenant, so ``aud`` alone does not prove
        # the token was minted for Okta One. The ``cid`` (client_id) claim
        # identifies the app the token was actually issued to — pin it to our
        # own client_id so a token obtained from a *different* app in the same
        # org (e.g. Studio) cannot be replayed against this API.
        token_cid = claims.get("cid")
        if token_cid != self.client_id:
            logger.warning(
                "Access token client_id mismatch — token issued for a different app",
                token_cid=token_cid,
            )
            emit_metric(
                "JWTValidationFailure",
                1,
                unit="Count",
                dimensions={"reason": "cid_mismatch", "token_type": "access_token"},
            )
            raise ValueError("Access token was not issued for this application")

        return claims
