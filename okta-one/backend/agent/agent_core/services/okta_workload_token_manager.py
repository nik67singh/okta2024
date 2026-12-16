"""
Okta Workload Identity Token Manager.

Authenticates the AI agent workload principal (wlpwd...) using private key JWT
(RFC 7523), then performs RFC 8693 OBO token exchange so delegated tokens carry:
  sub  = calling user's Okta UUID   (FGA applied per-user on the MCP)
  act  = { sub: agent_workload_id } (agent identity, from managed connection)
  aud  = https://mcp.rag.demo
  scp  = [rag:search]

The private key is stored in AWS Secrets Manager as a JWK JSON string under
the field `private_key_jwk`. Full secret shape:
  {
    "client_id":       "wlpwd56cktxRfQHRi1d7",
    "private_key_jwk": "{...RSA JWK with private fields...}",
    "token_endpoint":  "https://ooo-ai.oktapreview.com/oauth2/<asId>/v1/token",
    "audience":        "https://mcp.rag.demo",
    "scope":           "rag:search"
  }
"""
import json
import time
import uuid
from observability import get_logger
from typing import Dict, Optional, Tuple

import aiohttp

from agent_core.core.secrets import SecretsManager

logger = get_logger(__name__)

_CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
_TOKEN_EXCHANGE_GRANT  = "urn:ietf:params:oauth:grant-type:token-exchange"
_AT_TOKEN_TYPE         = "urn:ietf:params:oauth:token-type:access_token"


def _load_private_key_from_jwk(jwk_str: str):
    """Return a cryptography RSAPrivateKey from a JWK JSON string."""
    from cryptography.hazmat.primitives.asymmetric.rsa import (
        RSAPrivateNumbers, RSAPublicNumbers,
    )
    from cryptography.hazmat.backends import default_backend
    import base64

    def _b64url_to_int(s: str) -> int:
        padded = s + "=" * (-len(s) % 4)
        return int.from_bytes(base64.urlsafe_b64decode(padded), "big")

    jwk = json.loads(jwk_str)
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
    return priv.private_key(default_backend())


def _build_client_assertion(client_id: str, token_endpoint: str, private_key, kid: str) -> str:
    """Build a signed JWT for private_key_jwt client authentication (RFC 7523)."""
    import jwt as _jwt
    from cryptography.hazmat.primitives.serialization import (
        Encoding, PrivateFormat, NoEncryption,
    )

    pem = private_key.private_bytes(Encoding.PEM, PrivateFormat.TraditionalOpenSSL, NoEncryption())
    now = int(time.time())
    return _jwt.encode(
        {
            "iss": client_id,
            "sub": client_id,
            "aud": token_endpoint,
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": now + 300,
        },
        pem,
        algorithm="RS256",
        headers={"kid": kid},
    )


class OktaWorkloadTokenManager:
    """Manages Okta AI agent workload identity tokens.

    Actor tokens (agent M2M via private key JWT) are cached per secret.
    Delegated tokens (OBO) are NOT cached — user-specific and short-lived.
    """

    def __init__(self, secrets_manager: Optional[SecretsManager] = None, cache_ttl: int = 3300):
        self._sm = secrets_manager or SecretsManager()
        self._cache_ttl = cache_ttl
        # actor token cache: secret_name → (token, expires_at, private_key, kid)
        self._actor_cache: Dict[str, Tuple[str, float]] = {}
        self._key_cache: Dict[str, tuple] = {}  # secret_name → (private_key, kid)

    async def get_delegated_token(self, aws_secret_name: str, user_access_token: str) -> str:
        """OBO token exchange: user is the subject, agent is the actor.

        Returns a delegated token with sub=user, act={sub:agent}, aud=mcp audience.
        """
        config = await self._load_config(aws_secret_name)
        private_key, kid = await self._get_key(aws_secret_name, config)
        actor_token = await self._get_actor_token(aws_secret_name, config, private_key, kid)
        return await self._exchange(config, private_key, kid, user_access_token, actor_token)

    async def _load_config(self, secret_name: str) -> Dict:
        secret = await self._sm.get_secret_async(secret_name)
        for field in ("client_id", "private_key_jwk", "token_endpoint"):
            if field not in secret:
                raise ValueError(
                    f"Okta workload secret '{secret_name}' missing '{field}'. "
                    f"Keys: {list(secret.keys())}"
                )
        return secret

    async def _get_key(self, cache_key: str, config: Dict):
        if cache_key not in self._key_cache:
            pk = _load_private_key_from_jwk(config["private_key_jwk"])
            kid = json.loads(config["private_key_jwk"]).get("kid", "")
            self._key_cache[cache_key] = (pk, kid)
        return self._key_cache[cache_key]

    async def _get_actor_token(self, cache_key: str, config: Dict, private_key, kid: str) -> str:
        cached = self._actor_cache.get(cache_key)
        if cached:
            token, expires_at = cached
            if time.time() < expires_at - 60:
                return token

        assertion = _build_client_assertion(
            config["client_id"], config["token_endpoint"], private_key, kid
        )
        data = {
            "grant_type":            "client_credentials",
            "client_assertion_type": _CLIENT_ASSERTION_TYPE,
            "client_assertion":      assertion,
            "scope":                 config.get("scope", ""),
        }
        token = await self._post_token(config["token_endpoint"], data)
        self._actor_cache[cache_key] = (token, time.time() + self._cache_ttl)
        logger.info("Workload actor token obtained", secret=cache_key,
                    client_id=config["client_id"])
        return token

    async def _exchange(self, config: Dict, private_key, kid: str,
                        user_token: str, actor_token: str) -> str:
        assertion = _build_client_assertion(
            config["client_id"], config["token_endpoint"], private_key, kid
        )
        data = {
            "grant_type":            _TOKEN_EXCHANGE_GRANT,
            "client_assertion_type": _CLIENT_ASSERTION_TYPE,
            "client_assertion":      assertion,
            "subject_token":         user_token,
            "subject_token_type":    _AT_TOKEN_TYPE,
            "actor_token":           actor_token,
            "actor_token_type":      _AT_TOKEN_TYPE,
            "audience":              config.get("audience", ""),
            "scope":                 config.get("scope", ""),
        }
        token = await self._post_token(config["token_endpoint"], data)
        logger.info("Workload OBO exchange succeeded",
                    audience=config.get("audience"),
                    scope=config.get("scope"),
                    client_id=config["client_id"])
        return token

    async def _post_token(self, endpoint: str, data: Dict) -> str:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                endpoint,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                body = await resp.json()
                if resp.status != 200:
                    raise RuntimeError(
                        f"Okta workload token request failed ({resp.status}): "
                        f"{body.get('error_description', body)}"
                    )
                token = body.get("access_token")
                if not token:
                    raise ValueError(f"No access_token in response: {body}")
                return token
