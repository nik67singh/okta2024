"""
Okta JWT authentication middleware for MCP servers.

This module provides JWT token validation using Okta's public keys (JWKS).
It implements automatic key rotation handling and token validation.
"""

import time
from functools import wraps
from typing import Optional, List, Dict
from dataclasses import dataclass, field

import requests
import structlog
from jose import jwt, JWTError
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = structlog.get_logger(__name__)


@dataclass
class OktaJwtConfig:
    """Okta JWT validation configuration."""
    domain: str
    audience: str
    issuer: str
    algorithms: List[str] = field(default_factory=lambda: ["RS256"])
    enabled: bool = True
    jwks_cache_duration: int = 3600  # 1 hour
    jwks_uri: str | None = None      # Override JWKS URL (default: https://{domain}/.well-known/jwks.json)


class OktaJwtValidator:
    """
    Handles Okta JWT validation with automatic key rotation.

    This validator:
    - Fetches and caches Okta public keys (JWKS)
    - Validates JWT token signatures cryptographically
    - Handles automatic key rotation
    - Checks token claims (issuer, audience, expiration)
    """

    def __init__(self, config: OktaJwtConfig):
        self.config = config
        self.jwks_url = config.jwks_uri or f"https://{config.domain}/.well-known/jwks.json"
        self._jwks_cache: Optional[Dict] = None
        self._jwks_cache_time: float = 0
        self._jwks_cache_duration = config.jwks_cache_duration

    def get_jwks(self, force_refresh: bool = False) -> dict:
        """
        Get Okta public keys (JWKS) with caching and force refresh option.

        Args:
            force_refresh: If True, bypass cache and fetch fresh keys

        Returns:
            dict: JWKS response containing public keys
        """
        current_time = time.time()
        cache_age = current_time - self._jwks_cache_time

        # Return cached keys if still valid and not forcing refresh
        if (not force_refresh and
            self._jwks_cache and
            cache_age < self._jwks_cache_duration):
            logger.debug("Using cached JWKS", cache_age_s=int(cache_age))
            return self._jwks_cache

        # Fetch fresh keys
        try:
            logger.info("Fetching JWKS", url=self.jwks_url, force_refresh=force_refresh)
            response = requests.get(self.jwks_url, timeout=10)
            response.raise_for_status()

            new_jwks = response.json()
            key_count = len(new_jwks.get('keys', []))

            # Log if keys have changed (key rotation detection)
            if self._jwks_cache:
                old_kids = {k.get('kid') for k in self._jwks_cache.get('keys', [])}
                new_kids = {k.get('kid') for k in new_jwks.get('keys', [])}

                if old_kids != new_kids:
                    logger.warning("JWKS keys rotated", old_kids=old_kids, new_kids=new_kids)
                else:
                    logger.debug("JWKS keys unchanged")

            self._jwks_cache = new_jwks
            self._jwks_cache_time = current_time

            logger.info("JWKS keys cached", key_count=key_count)
            return self._jwks_cache

        except requests.RequestException as e:
            logger.error("Failed to fetch JWKS", error=str(e))

            # Return stale cache if available (better than failing)
            if self._jwks_cache:
                logger.warning("Using stale JWKS cache", cache_age_s=int(cache_age))
                return self._jwks_cache

            raise ValueError(f"Cannot fetch JWKS and no cache available: {e}")

    def get_signing_key(self, token_header: dict, retry_on_missing: bool = True) -> str:
        """
        Get the public key that matches the token's key ID.

        Implements automatic key refresh if key is not found in cache.
        This handles Okta key rotation seamlessly.

        Args:
            token_header: Decoded JWT header containing 'kid'
            retry_on_missing: If True and key not found, refresh JWKS once

        Returns:
            str: PEM-formatted public key

        Raises:
            ValueError: If key cannot be found
        """
        kid = token_header.get('kid')
        if not kid:
            raise ValueError("Token header missing 'kid' (key ID)")

        # Try to find key in current cache
        jwks = self.get_jwks(force_refresh=False)

        for key in jwks.get('keys', []):
            if key.get('kid') == kid:
                logger.debug("Found matching key", kid=kid)
                from jose.backends import RSAKey
                rsa_key = RSAKey(key, algorithm='RS256')
                return rsa_key.to_pem().decode('utf-8')

        # Key not found in cache - might be a new key from rotation
        if retry_on_missing:
            logger.warning("Key not found in cache, refreshing JWKS", kid=kid)

            jwks = self.get_jwks(force_refresh=True)

            for key in jwks.get('keys', []):
                if key.get('kid') == kid:
                    logger.info("Found matching key after refresh", kid=kid)
                    from jose.backends import RSAKey
                    rsa_key = RSAKey(key, algorithm='RS256')
                    return rsa_key.to_pem().decode('utf-8')

        available_kids = [k.get('kid') for k in jwks.get('keys', [])]
        raise ValueError(
            f"Unable to find matching key with kid: {kid}. "
            f"Available keys: {available_kids}. "
            f"Token may be using an old or invalid key."
        )

    def validate_token(self, token: str) -> dict:
        """
        Validate Okta JWT token with automatic key rotation handling.

        This performs:
        1. Decode JWT header to get key ID
        2. Fetch matching public key from JWKS
        3. Verify signature cryptographically
        4. Validate claims (issuer, audience, expiration)

        Args:
            token: JWT token string

        Returns:
            dict: Decoded token payload

        Raises:
            JWTError: If token is invalid
        """
        if not self.config.enabled:
            logger.warning("Okta JWT validation is DISABLED")
            return {"sub": "anonymous", "scope": ""}

        try:
            unverified_header = jwt.get_unverified_header(token)
            logger.debug("Token header decoded", header=unverified_header)

            try:
                public_key = self.get_signing_key(unverified_header, retry_on_missing=True)
            except ValueError as e:
                logger.error("Cannot find signing key", error=str(e))
                raise JWTError(f"Invalid token: {e}")

            payload = jwt.decode(
                token,
                public_key,
                algorithms=self.config.algorithms,
                audience=self.config.audience,
                issuer=self.config.issuer,
                options={
                    'verify_signature': True,
                    'verify_aud': True,
                    'verify_iat': True,
                    'verify_exp': True,
                    'verify_iss': True,
                }
            )

            logger.info("Token validated", subject=payload.get('sub'))
            logger.debug("Token payload", payload=payload)

            return payload

        except jwt.ExpiredSignatureError:
            logger.warning("Token has expired")
            raise JWTError("Token has expired")
        except jwt.JWTClaimsError as e:
            logger.warning("Token claims validation failed", error=str(e))
            raise JWTError(f"Token claims invalid: {e}")
        except JWTError:
            raise
        except Exception as e:
            logger.error("Token validation failed", error=str(e), exc_info=True)
            raise JWTError(f"Token validation failed: {e}")

    def check_scope(self, token_payload: dict, required_scope: str) -> bool:
        """
        Check if token has required scope.

        Args:
            token_payload: Decoded JWT payload
            required_scope: Required scope (e.g., 'read:incidents')

        Returns:
            bool: True if token has required scope
        """
        token_scopes = token_payload.get('scope', '').split()

        if required_scope in token_scopes:
            logger.debug("Token has required scope", scope=required_scope)
            return True

        logger.warning("Token missing required scope", required=required_scope, has=token_scopes)
        return False

    def get_cache_stats(self) -> dict:
        """Get JWKS cache statistics for monitoring."""
        if not self._jwks_cache:
            return {
                "cached": False,
                "age_seconds": None,
                "key_count": 0
            }

        cache_age = time.time() - self._jwks_cache_time
        key_count = len(self._jwks_cache.get('keys', []))

        return {
            "cached": True,
            "age_seconds": int(cache_age),
            "key_count": key_count,
            "cache_duration": self._jwks_cache_duration,
            "is_stale": cache_age > self._jwks_cache_duration
        }


def extract_token(auth_header: Optional[str]) -> Optional[str]:
    """
    Extract JWT token from Authorization header.

    Args:
        auth_header: Authorization header value (e.g., "Bearer <token>")

    Returns:
        str: JWT token or None
    """
    if not auth_header:
        logger.warning("No Authorization header provided")
        return None

    parts = auth_header.split()

    if len(parts) != 2 or parts[0].lower() != 'bearer':
        logger.warning("Invalid Authorization header format")
        return None

    return parts[1]


def require_auth(validator: OktaJwtValidator, required_scope: Optional[str] = None):
    """
    Decorator to require authentication for Starlette routes.

    This decorator:
    - Extracts token from Authorization header
    - Validates token signature and claims
    - Checks required scope if specified
    - Returns 401/403 if validation fails

    Args:
        validator: OktaJwtValidator instance
        required_scope: Optional scope required

    Returns:
        Decorator function
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(request: Request, *args, **kwargs):
            if not validator.config.enabled:
                logger.warning("Auth is disabled, allowing request")
                request.state.token_payload = {"sub": "anonymous", "scope": ""}
                return await func(request, *args, **kwargs)

            client_ip = request.client.host if request.client else "unknown"
            logger.info("Auth check", method=request.method, path=request.url.path, client_ip=client_ip)

            auth_header = request.headers.get('Authorization')
            token = extract_token(auth_header)

            if not token:
                logger.error("Auth denied, no valid token", path=request.url.path, client_ip=client_ip)
                return JSONResponse(
                    content={
                        "error": "unauthorized",
                        "message": "No authorization token provided. Please include 'Authorization: Bearer <token>' header."
                    },
                    status_code=401
                )

            try:
                payload = validator.validate_token(token)
                logger.info("Auth success", subject=payload.get('sub'), path=request.url.path)
            except JWTError as e:
                logger.error("Auth denied, token validation failed", path=request.url.path, client_ip=client_ip, error=str(e))
                return JSONResponse(
                    content={
                        "error": "unauthorized",
                        "message": str(e)
                    },
                    status_code=401
                )

            if required_scope and not validator.check_scope(payload, required_scope):
                logger.error("Auth denied, insufficient permissions", path=request.url.path, client_ip=client_ip, required=required_scope, has=payload.get('scope', 'none'))
                return JSONResponse(
                    content={
                        "error": "forbidden",
                        "message": f"Insufficient permissions. Required scope: {required_scope}"
                    },
                    status_code=403
                )

            request.state.token_payload = payload

            return await func(request, *args, **kwargs)

        return wrapper
    return decorator
