"""Okta JWT authentication for the Workday MCP.

Validates inbound JWTs against Okta's JWKS with automatic key-rotation
handling. Mirrors servicenow-mcp's validator — kept as a per-MCP copy
until a shared auth package is extracted.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import requests
import structlog
from jose import jwt, JWTError

logger = structlog.get_logger(__name__)


@dataclass
class OktaJwtConfig:
    domain: str
    audience: str
    issuer: str
    algorithms: list[str] = field(default_factory=lambda: ["RS256"])
    enabled: bool = True
    jwks_cache_duration: int = 3600
    jwks_uri: str | None = None


class OktaJwtValidator:
    """Validates Okta JWTs with automatic JWKS caching + kid rotation."""

    def __init__(self, config: OktaJwtConfig):
        self.config = config
        self.jwks_url = config.jwks_uri or f"https://{config.domain}/.well-known/jwks.json"
        self._jwks_cache: dict | None = None
        self._jwks_cache_time: float = 0
        self._jwks_cache_duration = config.jwks_cache_duration

    def get_jwks(self, force_refresh: bool = False) -> dict:
        current_time = time.time()
        cache_age = current_time - self._jwks_cache_time

        if (not force_refresh and self._jwks_cache and cache_age < self._jwks_cache_duration):
            logger.debug("Using cached JWKS", cache_age_s=int(cache_age))
            return self._jwks_cache

        try:
            logger.info("Fetching JWKS", url=self.jwks_url, force_refresh=force_refresh)
            response = requests.get(self.jwks_url, timeout=10)
            response.raise_for_status()

            new_jwks = response.json()
            key_count = len(new_jwks.get("keys", []))

            if self._jwks_cache:
                old_kids = {k.get("kid") for k in self._jwks_cache.get("keys", [])}
                new_kids = {k.get("kid") for k in new_jwks.get("keys", [])}
                if old_kids != new_kids:
                    logger.warning("JWKS keys rotated", old_kids=old_kids, new_kids=new_kids)

            self._jwks_cache = new_jwks
            self._jwks_cache_time = current_time
            logger.info("JWKS keys cached", key_count=key_count)
            return self._jwks_cache

        except requests.RequestException as e:
            logger.error("Failed to fetch JWKS", error=str(e))
            if self._jwks_cache:
                logger.warning("Using stale JWKS cache", cache_age_s=int(cache_age))
                return self._jwks_cache
            raise ValueError(f"Cannot fetch JWKS and no cache available: {e}")

    def get_signing_key(self, token_header: dict, retry_on_missing: bool = True) -> str:
        kid = token_header.get("kid")
        if not kid:
            raise ValueError("Token header missing 'kid' (key ID)")

        jwks = self.get_jwks(force_refresh=False)
        for key in jwks.get("keys", []):
            if key.get("kid") == kid:
                from jose.backends import RSAKey
                return RSAKey(key, algorithm="RS256").to_pem().decode("utf-8")

        if retry_on_missing:
            logger.warning("Key not found in cache, refreshing JWKS", kid=kid)
            jwks = self.get_jwks(force_refresh=True)
            for key in jwks.get("keys", []):
                if key.get("kid") == kid:
                    from jose.backends import RSAKey
                    return RSAKey(key, algorithm="RS256").to_pem().decode("utf-8")

        available_kids = [k.get("kid") for k in jwks.get("keys", [])]
        raise ValueError(
            f"Unable to find matching key with kid: {kid}. "
            f"Available keys: {available_kids}."
        )

    def validate_token(self, token: str) -> dict:
        if not self.config.enabled:
            logger.warning("Okta JWT validation is DISABLED")
            return {"sub": "anonymous", "scope": ""}

        try:
            unverified_header = jwt.get_unverified_header(token)
            try:
                public_key = self.get_signing_key(unverified_header, retry_on_missing=True)
            except ValueError as e:
                raise JWTError(f"Invalid token: {e}")

            payload = jwt.decode(
                token,
                public_key,
                algorithms=self.config.algorithms,
                audience=self.config.audience,
                issuer=self.config.issuer,
                options={
                    "verify_signature": True,
                    "verify_aud": True,
                    "verify_iat": True,
                    "verify_exp": True,
                    "verify_iss": True,
                },
            )
            logger.info("Token validated", subject=payload.get("sub"))
            return payload

        except jwt.ExpiredSignatureError:
            raise JWTError("Token has expired")
        except jwt.JWTClaimsError as e:
            raise JWTError(f"Token claims invalid: {e}")
        except JWTError:
            raise
        except Exception as e:
            logger.error("Token validation failed", error=str(e), exc_info=True)
            raise JWTError(f"Token validation failed: {e}")


def extract_token(auth_header: str | None) -> str | None:
    if not auth_header:
        return None
    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1]
