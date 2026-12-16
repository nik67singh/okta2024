"""
Auth0 JWT authentication middleware for MCP servers.

This module provides JWT token validation using Auth0's public keys (JWKS).
It implements automatic key rotation handling and token validation.
"""

import logging
import time
from functools import wraps
from typing import Optional, List, Dict
from dataclasses import dataclass, field

import requests
from jose import jwt, JWTError
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)


@dataclass
class Auth0Config:
    """Auth0 configuration."""
    domain: str
    audience: str
    issuer: str
    algorithms: List[str] = field(default_factory=lambda: ["RS256"])
    enabled: bool = True
    jwks_cache_duration: int = 3600  # 1 hour


class Auth0Validator:
    """
    Handles Auth0 JWT validation with automatic key rotation.
    
    This validator:
    - Fetches and caches Auth0 public keys (JWKS)
    - Validates JWT token signatures cryptographically
    - Handles automatic key rotation
    - Checks token claims (issuer, audience, expiration)
    """
    
    def __init__(self, config: Auth0Config):
        self.config = config
        self.jwks_url = f"https://{config.domain}/.well-known/jwks.json"
        self._jwks_cache: Optional[Dict] = None
        self._jwks_cache_time: float = 0
        self._jwks_cache_duration = config.jwks_cache_duration
    
    def get_jwks(self, force_refresh: bool = False) -> dict:
        """
        Get Auth0 public keys (JWKS) with caching and force refresh option.
        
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
            logger.debug(f"Using cached JWKS (age: {cache_age:.0f}s)")
            return self._jwks_cache
        
        # Fetch fresh keys
        try:
            logger.info(f"Fetching JWKS from {self.jwks_url} (force_refresh={force_refresh})")
            response = requests.get(self.jwks_url, timeout=10)
            response.raise_for_status()
            
            new_jwks = response.json()
            key_count = len(new_jwks.get('keys', []))
            
            # Log if keys have changed (key rotation detection)
            if self._jwks_cache:
                old_kids = {k.get('kid') for k in self._jwks_cache.get('keys', [])}
                new_kids = {k.get('kid') for k in new_jwks.get('keys', [])}
                
                if old_kids != new_kids:
                    logger.warning(
                        f"🔄 JWKS keys have changed (rotation detected)! "
                        f"Old: {old_kids}, New: {new_kids}"
                    )
                else:
                    logger.debug("JWKS keys unchanged")
            
            self._jwks_cache = new_jwks
            self._jwks_cache_time = current_time
            
            logger.info(f"✅ Successfully cached {key_count} JWKS keys")
            return self._jwks_cache
            
        except requests.RequestException as e:
            logger.error(f"❌ Failed to fetch JWKS: {e}")
            
            # Return stale cache if available (better than failing)
            if self._jwks_cache:
                logger.warning(
                    f"⚠️  Using stale JWKS cache (age: {cache_age:.0f}s) due to fetch failure"
                )
                return self._jwks_cache
            
            raise ValueError(f"Cannot fetch JWKS and no cache available: {e}")
    
    def get_signing_key(self, token_header: dict, retry_on_missing: bool = True) -> str:
        """
        Get the public key that matches the token's key ID.
        
        Implements automatic key refresh if key is not found in cache.
        This handles Auth0 key rotation seamlessly.
        
        Args:
            token_header: Decoded JWT header containing 'kid'
            retry_on_missing: If True and key not found, refresh JWKS once
            
        Returns:
            str: PEM-formatted public key
            
        Raises:
            ValueError: If key cannot be found
        """
        # Get the key ID from token header
        kid = token_header.get('kid')
        if not kid:
            raise ValueError("Token header missing 'kid' (key ID)")
        
        # Try to find key in current cache
        jwks = self.get_jwks(force_refresh=False)
        
        for key in jwks.get('keys', []):
            if key.get('kid') == kid:
                logger.debug(f"✅ Found matching key for kid: {kid}")
                from jose.backends import RSAKey
                rsa_key = RSAKey(key, algorithm='RS256')
                return rsa_key.to_pem().decode('utf-8')
        
        # Key not found in cache - might be a new key from rotation
        if retry_on_missing:
            logger.warning(
                f"🔄 Key with kid '{kid}' not found in cache. "
                f"Auth0 may have rotated keys. Refreshing JWKS..."
            )
            
            # Force refresh JWKS and try again (but only once)
            jwks = self.get_jwks(force_refresh=True)
            
            for key in jwks.get('keys', []):
                if key.get('kid') == kid:
                    logger.info(f"✅ Found matching key after refresh: {kid}")
                    from jose.backends import RSAKey
                    rsa_key = RSAKey(key, algorithm='RS256')
                    return rsa_key.to_pem().decode('utf-8')
        
        # Still not found - this is a problem
        available_kids = [k.get('kid') for k in jwks.get('keys', [])]
        raise ValueError(
            f"❌ Unable to find matching key with kid: {kid}. "
            f"Available keys: {available_kids}. "
            f"Token may be using an old or invalid key."
        )
    
    def validate_token(self, token: str) -> dict:
        """
        Validate Auth0 JWT token with automatic key rotation handling.
        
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
            logger.warning("⚠️  Auth0 validation is DISABLED")
            return {"sub": "anonymous", "scope": ""}
        
        try:
            # 1. Decode header without verification to get key ID
            unverified_header = jwt.get_unverified_header(token)
            logger.debug(f"Token header: {unverified_header}")
            
            # 2. Get the public key for this token (with auto-refresh on missing key)
            try:
                public_key = self.get_signing_key(unverified_header, retry_on_missing=True)
            except ValueError as e:
                logger.error(f"❌ Cannot find signing key: {e}")
                raise JWTError(f"Invalid token: {e}")
            
            # 3. Verify and decode the token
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
            
            logger.info(f"✅ Token validated successfully for subject: {payload.get('sub')}")
            logger.debug(f"Token payload: {payload}")
            
            return payload
            
        except jwt.ExpiredSignatureError:
            logger.warning("⏰ Token has expired")
            raise JWTError("Token has expired")
        except jwt.JWTClaimsError as e:
            logger.warning(f"❌ Token claims validation failed: {e}")
            raise JWTError(f"Token claims invalid: {e}")
        except JWTError:
            raise  # Re-raise JWTError as-is
        except Exception as e:
            logger.error(f"❌ Token validation failed: {e}", exc_info=True)
            raise JWTError(f"Token validation failed: {e}")
    
    def check_scope(self, token_payload: dict, required_scope: str) -> bool:
        """
        Check if token has required scope.
        
        Args:
            token_payload: Decoded JWT payload
            required_scope: Required scope (e.g., 'read:kendra')
            
        Returns:
            bool: True if token has required scope
        """
        token_scopes = token_payload.get('scope', '').split()
        
        if required_scope in token_scopes:
            logger.debug(f"✅ Token has required scope: {required_scope}")
            return True
        
        logger.warning(
            f"❌ Token missing required scope. "
            f"Required: {required_scope}, Has: {token_scopes}"
        )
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
        logger.warning("❌ AUTH FAILED: No Authorization header provided")
        return None
    
    parts = auth_header.split()
    
    if len(parts) != 2 or parts[0].lower() != 'bearer':
        logger.warning(f"❌ AUTH FAILED: Invalid Authorization header format: {auth_header[:20]}...")
        return None
    
    token_preview = parts[1][:20] + "..." if len(parts[1]) > 20 else parts[1]
    logger.debug(f"🔍 Token extracted: {token_preview}")
    return parts[1]


def require_auth(validator: Auth0Validator, required_scope: Optional[str] = None):
    """
    Decorator to require authentication for Starlette routes.
    
    This decorator:
    - Extracts token from Authorization header
    - Validates token signature and claims
    - Checks required scope if specified
    - Returns 401/403 if validation fails
    
    Args:
        validator: Auth0Validator instance
        required_scope: Optional scope required (e.g., 'read:kendra')
        
    Returns:
        Decorator function
    
    Example:
        @app.route('/protected')
        @require_auth(validator, required_scope='read:kendra')
        async def protected_route(request: Request):
            # Access token payload via request.state.token_payload
            return JSONResponse({"message": "success"})
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(request: Request, *args, **kwargs):
            # Skip auth if disabled
            if not validator.config.enabled:
                logger.warning("⚠️  Auth is disabled, allowing request")
                request.state.token_payload = {"sub": "anonymous", "scope": ""}
                return await func(request, *args, **kwargs)
            
            # Log the incoming request
            client_ip = request.client.host if request.client else "unknown"
            logger.info(f"🔐 AUTH CHECK: {request.method} {request.url.path} from {client_ip}")
            
            # Extract token
            auth_header = request.headers.get('Authorization')
            token = extract_token(auth_header)
            
            if not token:
                logger.error(f"❌ AUTH DENIED: No valid token provided for {request.url.path} from {client_ip}")
                return JSONResponse(
                    content={
                        "error": "unauthorized",
                        "message": "No authorization token provided. Please include 'Authorization: Bearer <token>' header."
                    },
                    status_code=401
                )
            
            # Validate token
            try:
                payload = validator.validate_token(token)
                logger.info(f"✅ AUTH SUCCESS: Token validated for subject '{payload.get('sub')}' accessing {request.url.path}")
            except JWTError as e:
                logger.error(f"❌ AUTH DENIED: Token validation failed for {request.url.path} from {client_ip}: {e}")
                return JSONResponse(
                    content={
                        "error": "unauthorized",
                        "message": str(e)
                    },
                    status_code=401
                )
            
            # Check scope if required
            if required_scope and not validator.check_scope(payload, required_scope):
                logger.error(
                    f"❌ AUTH DENIED: Insufficient permissions for {request.url.path} from {client_ip}. "
                    f"Required: '{required_scope}', Has: {payload.get('scope', 'none')}"
                )
                return JSONResponse(
                    content={
                        "error": "forbidden",
                        "message": f"Insufficient permissions. Required scope: {required_scope}"
                    },
                    status_code=403
                )
            
            # Store payload in request state for use in route
            request.state.token_payload = payload
            
            return await func(request, *args, **kwargs)
        
        return wrapper
    return decorator
