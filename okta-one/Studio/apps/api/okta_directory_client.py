"""Client for Okta's Users Management API (GET /api/v1/users), used to look up people in the
Okta directory. Authenticates via a dedicated OAuth 2.0 client_credentials service app —
separate from Studio's own OIDC login app (OKTA_CLIENT_ID in config.py), which carries no
Management API scopes.

Two Okta requirements stack here, both non-negotiable for this app:

1. **private_key_jwt, not client_secret** — Okta's Org Authorization Server refuses
   client_secret auth for client_credentials grants ("Client Credentials requests to the Org
   Authorization Server must use the private_key_jwt token_endpoint_auth_method"). So the
   token request is authenticated with a signed JWT assertion (RFC 7523), built from a
   private key read straight off OKTA_DIRECTORY_PRIVATE_KEY_JWK (a JWK JSON string) — plain
   os.getenv, same convention as OKTA_CLIENT_SECRET in config.py, just holding a signing key
   instead of a shared secret. Same JWK shape backend/agent's okta_workload_token_manager.py
   uses for its own private_key_jwt flow (that one reads its key from a dedicated Secrets
   Manager entry instead — different runtime, different config convention).

2. **DPoP (RFC 9449)** — this service app additionally enforces sender-constrained tokens.
   Every token request AND every resource-server call must carry a `DPoP` header: a
   short-lived proof JWT, signed by an EC key pair generated once per client instance, that
   binds the request to that key. Okta also requires a server-issued nonce on both the token
   endpoint and the resource server — the first attempt gets rejected with `use_dpop_nonce`
   and a `DPoP-Nonce` response header; the retry embeds that nonce in the next proof.
   `_get_access_token`/`search_users` each do that one-retry dance. Note the DPoP proof key
   (EC, ephemeral, never leaves this process) is unrelated to the private_key_jwt signing key
   (whatever Okta issued, RSA or EC, persisted in Secrets Manager) — they solve different
   problems and must not be confused.

Token-caching shape (expiry with a 10s buffer) mirrors middleware/fga_auth.py's FgaClient,
the closest existing precedent in this codebase for an OAuth2 client-credentials-backed HTTP
client — that app uses plain client_secret with no private_key_jwt or DPoP.
"""
import base64
import json
import time
import uuid
import hashlib
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import httpx
import jwt as pyjwt
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateNumbers, RSAPublicNumbers

from config import (
    OKTA_DIRECTORY_CLIENT_ID,
    OKTA_DIRECTORY_PRIVATE_KEY_JWK,
    OKTA_DIRECTORY_SCOPE,
    OKTA_DIRECTORY_TOKEN_URL,
    OKTA_ORG_URL,
)
from observability import get_logger

logger = get_logger(__name__)

# Fixed projection for every search — callers never supply their own `fields`, since the
# response DTO (schemas.OktaUserSummary) is a trimmed, fixed shape regardless of what Okta
# would otherwise return. `status` isn't in that DTO but must stay in the projection: a
# `q`-only request can't carry the active-status filter server-side (see search_users), so
# it's filtered client-side afterward and needs `status` on the raw object to do that.
_FIELDS = "status,profile:(firstName,lastName,email)"

_CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"

# Always applied — this lookup only ever wants people who can actually be reached/assigned,
# never deprovisioned/suspended/etc.
_ACTIVE_FILTER = 'status eq "ACTIVE"'


class OktaDirectoryNotConfigured(Exception):
    """Raised when OKTA_DIRECTORY_CLIENT_ID / OKTA_DIRECTORY_PRIVATE_KEY_JWK (or org URL) is
    unset or malformed.
    """


def _b64url_uint(n: int, length: int = 32) -> str:
    return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()


def _b64url_to_int(s: str) -> int:
    padded = s + "=" * (-len(s) % 4)
    return int.from_bytes(base64.urlsafe_b64decode(padded), "big")


def _b64url_sha256(value: str) -> str:
    digest = hashlib.sha256(value.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _load_private_key_from_jwk(jwk: Dict[str, Any]):
    """RSA or EC private key from a JWK dict — whichever Okta issued for this app."""
    kty = jwk.get("kty")
    if kty == "RSA":
        pub = RSAPublicNumbers(e=_b64url_to_int(jwk["e"]), n=_b64url_to_int(jwk["n"]))
        priv = RSAPrivateNumbers(
            p=_b64url_to_int(jwk["p"]),
            q=_b64url_to_int(jwk["q"]),
            d=_b64url_to_int(jwk["d"]),
            dmp1=_b64url_to_int(jwk["dp"]),
            dmq1=_b64url_to_int(jwk["dq"]),
            iqmp=_b64url_to_int(jwk["qi"]),
            public_numbers=pub,
        )
        return priv.private_key(default_backend()), "RS256"
    if kty == "EC":
        d = _b64url_to_int(jwk["d"])
        return ec.derive_private_key(d, ec.SECP256R1(), default_backend()), "ES256"
    raise ValueError(f"Unsupported private_key_jwk kty: {kty!r}")


def _dpop_nonce_error(response: httpx.Response) -> Optional[str]:
    """The DPoP-Nonce Okta wants retried with, if this response is a `use_dpop_nonce` refusal.

    None otherwise — including on a genuine failure that just happens to also carry a
    DPoP-Nonce header, since retrying that would loop forever without fixing anything.
    """
    try:
        error = response.json().get("error")
    except Exception:
        error = None
    if error != "use_dpop_nonce":
        return None
    return response.headers.get("dpop-nonce")


class OktaDirectoryClient:
    def __init__(self, org_url: str, client_id: str, signing_key, signing_alg: str, kid: str,
                 scope: str, token_url: str):
        self.org_url = org_url
        self.client_id = client_id
        self.signing_key = signing_key
        self.signing_alg = signing_alg
        self.kid = kid
        self.scope = scope
        self.token_url = token_url
        self._access_token: Optional[str] = None
        self._token_expiry: Optional[datetime] = None

        # DPoP key pair, generated once per client instance and never sent anywhere — only its
        # public half (as a JWK) travels, embedded in each proof. Distinct from `signing_key`
        # above: that one authenticates the CLIENT (private_key_jwt, RFC 7523); this one binds
        # each individual request to a possession-proof (DPoP, RFC 9449). Okta binds the
        # access token to this key (via its thumbprint), so the SAME key must sign every proof
        # for that token's lifetime; a fresh key per request would make every resource call
        # look like a different client and get rejected.
        self._dpop_key = ec.generate_private_key(ec.SECP256R1())
        pub = self._dpop_key.public_key().public_numbers()
        self._dpop_jwk = {
            "kty": "EC",
            "crv": "P-256",
            "x": _b64url_uint(pub.x),
            "y": _b64url_uint(pub.y),
        }
        # Server-issued nonces, cached per endpoint (token vs. resource) since Okta tracks
        # them separately. Seeded on the first `use_dpop_nonce` refusal, then reused until
        # Okta issues a new one.
        self._token_nonce: Optional[str] = None
        self._resource_nonce: Optional[str] = None

    def _client_assertion(self) -> str:
        """Signed JWT authenticating the client itself (private_key_jwt, RFC 7523).

        Short-lived (5 min) and single-use by convention (fresh `jti` every call) — built per
        token request, not cached, since Okta's replay window is narrow anyway.
        """
        now = int(time.time())
        return pyjwt.encode(
            {
                "iss": self.client_id,
                "sub": self.client_id,
                "aud": self.token_url,
                "jti": str(uuid.uuid4()),
                "iat": now,
                "exp": now + 300,
            },
            self.signing_key,
            algorithm=self.signing_alg,
            headers={"kid": self.kid} if self.kid else None,
        )

    def _dpop_proof(
        self, *, htm: str, htu: str, nonce: Optional[str], access_token: Optional[str] = None
    ) -> str:
        payload: Dict[str, Any] = {
            "jti": str(uuid.uuid4()),
            "htm": htm,
            "htu": htu,
            "iat": int(time.time()),
        }
        if nonce:
            payload["nonce"] = nonce
        if access_token:
            # Binds this proof to one specific access token — required on resource-server
            # calls (not the token endpoint, which has no access token yet).
            payload["ath"] = _b64url_sha256(access_token)
        return pyjwt.encode(
            payload,
            self._dpop_key,
            algorithm="ES256",
            headers={"typ": "dpop+jwt", "jwk": self._dpop_jwk},
        )

    async def _request_token(self) -> httpx.Response:
        dpop_proof = self._dpop_proof(htm="POST", htu=self.token_url, nonce=self._token_nonce)
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await client.post(
                self.token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_assertion_type": _CLIENT_ASSERTION_TYPE,
                    "client_assertion": self._client_assertion(),
                    "scope": self.scope,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded", "DPoP": dpop_proof},
            )

    async def _get_access_token(self) -> str:
        """OAuth2 client_credentials token, cached with expiry (10s buffer)."""
        if self._access_token and self._token_expiry and datetime.now() < (
            self._token_expiry - timedelta(seconds=10)
        ):
            return self._access_token

        response = await self._request_token()

        # First DPoP attempt on a fresh nonce always gets refused this way — retry once with
        # the nonce Okta just handed back.
        nonce = _dpop_nonce_error(response)
        if nonce:
            self._token_nonce = nonce
            response = await self._request_token()

        if response.status_code != 200:
            logger.error("okta_directory_token_request_failed", status_code=response.status_code)
            raise httpx.HTTPStatusError(
                "Okta directory token request failed", request=response.request, response=response
            )

        token_data = response.json()
        access_token = token_data.get("access_token")
        if not access_token:
            logger.error("okta_directory_token_response_missing_access_token")
            raise httpx.HTTPStatusError(
                "Okta directory token response missing access_token",
                request=response.request,
                response=response,
            )

        # Okta hands back a fresh nonce on every response, success or not — reuse it next time
        # rather than waiting to be told off again.
        next_nonce = response.headers.get("dpop-nonce")
        if next_nonce:
            self._token_nonce = next_nonce

        self._access_token = access_token
        expires_in = token_data.get("expires_in", 3600)
        self._token_expiry = datetime.now() + timedelta(seconds=expires_in)
        return self._access_token

    async def _request_users(self, access_token: str, params: Dict[str, Any]) -> httpx.Response:
        url = f"{self.org_url}/api/v1/users"
        proof = self._dpop_proof(
            htm="GET", htu=url, nonce=self._resource_nonce, access_token=access_token
        )
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await client.get(
                url,
                params=params,
                headers={"Authorization": f"DPoP {access_token}", "DPoP": proof},
            )

    async def search_users(
        self, *, q: Optional[str], search: Optional[str], limit: int
    ) -> List[Dict[str, Any]]:
        """GET /api/v1/users, filtered by `q` (simple prefix match) or `search` (SCIM
        expression) — never both in the same request, since Okta rejects that combination;
        if both are given, `search` takes priority and `q` is ignored. Always restricted to
        active users. Returns Okta's raw user objects; callers shape them into
        OktaUserSummary.

        The active-only restriction is applied two different ways depending on which param
        the caller used:
          - `search` present: AND the status clause directly into the SCIM expression —
            filtered server-side, so inactive users never cross the wire.
          - `q` only: no filter param can ride alongside it, so the request goes out
            unfiltered and results are filtered by `profile.status` client-side afterward.
        """
        access_token = await self._get_access_token()

        params: Dict[str, Any] = {"limit": limit, "fields": _FIELDS}
        if search:
            params["search"] = f"({search}) and {_ACTIVE_FILTER}"
        elif q:
            params["q"] = q

        response = await self._request_users(access_token, params)

        nonce = _dpop_nonce_error(response)
        if nonce:
            self._resource_nonce = nonce
            response = await self._request_users(access_token, params)

        if response.status_code != 200:
            raise httpx.HTTPStatusError(
                f"Okta Users API returned {response.status_code}",
                request=response.request,
                response=response,
            )

        next_nonce = response.headers.get("dpop-nonce")
        if next_nonce:
            self._resource_nonce = next_nonce

        users = response.json()
        if q and not search:
            users = [u for u in users if u.get("status") == "ACTIVE"]
        return users


_client: Optional[OktaDirectoryClient] = None


def get_okta_directory_client() -> OktaDirectoryClient:
    """Lazy singleton getter, same pattern as fga_auth.get_udp_fga_client().

    Raises OktaDirectoryNotConfigured when OKTA_DIRECTORY_CLIENT_ID / _PRIVATE_KEY_JWK / the
    org URL is unset or the JWK is malformed — the caller (the route) turns that into a 503.
    """
    global _client
    if _client is None:
        if not (OKTA_ORG_URL and OKTA_DIRECTORY_CLIENT_ID and OKTA_DIRECTORY_PRIVATE_KEY_JWK):
            raise OktaDirectoryNotConfigured(
                "OKTA_ORG_URL / OKTA_DIRECTORY_CLIENT_ID / OKTA_DIRECTORY_PRIVATE_KEY_JWK not configured"
            )

        try:
            jwk = json.loads(OKTA_DIRECTORY_PRIVATE_KEY_JWK)
            signing_key, signing_alg = _load_private_key_from_jwk(jwk)
        except Exception as exc:
            raise OktaDirectoryNotConfigured(
                f"OKTA_DIRECTORY_PRIVATE_KEY_JWK is not a valid JWK: {exc}"
            ) from exc

        _client = OktaDirectoryClient(
            org_url=OKTA_ORG_URL,
            client_id=OKTA_DIRECTORY_CLIENT_ID,
            signing_key=signing_key,
            signing_alg=signing_alg,
            kid=jwk.get("kid", ""),
            scope=OKTA_DIRECTORY_SCOPE,
            token_url=OKTA_DIRECTORY_TOKEN_URL,
        )
    return _client
