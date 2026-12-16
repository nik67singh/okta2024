"""
Auth0 Token Manager with AWS Secrets Manager integration and caching.

Fetches a machine-to-machine JWT via OAuth2 client_credentials flow.
The client_id / client_secret are stored in AWS Secrets Manager,
keyed by the aws_secret_name configured per tool server in the DB.
Token is cached for 55 minutes per secret_name (Auth0 tokens expire at 60 min).
"""
import os
from observability import get_logger
import time
import aiohttp
from typing import Optional, Dict

from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.secrets import SecretsManager
from agent_core.utils.env import env_bool

logger = get_logger(__name__)


class Auth0TokenManager:
    """Manages Auth0 tokens with caching and AWS Secrets Manager integration."""

    def __init__(
        self,
        secrets_manager: Optional[SecretsManager] = None,
        cache_ttl: int = 3300,
    ):
        """
        Initialize Auth0 Token Manager.

        Args:
            secrets_manager: SecretsManager instance (shared with ServiceContainer).
            cache_ttl: Cache time-to-live in seconds (default: 3300 = 55 min).
        """
        self.secret_name = os.getenv(
            "AUTH0_SECRET_NAME", "mcp-servers-auth0-client-credentials"
        )
        self.cache_ttl = cache_ttl

        # Token cache keyed by secret_name: {secret_name: (token, timestamp)}
        self._token_cache: Dict[str, tuple[str, float]] = {}

        # Auth0 configuration from environment
        self.auth0_domain = os.getenv(
            "AUTH0_DOMAIN", "bt-integration-services.us.auth0.com"
        )
        self.audience = os.getenv(
            "AUTH0_AUDIENCE", "https://api.okta-mcp-servers.com"
        )
        self.grant_type = os.getenv("AUTH0_GRANT_TYPE", "client_credentials")
        self.force_refresh = env_bool("AUTH0_FORCE_REFRESH", False)

        self.secrets_manager = secrets_manager or SecretsManager()

        logger.info(
            f"Auth0TokenManager initialized "
            f"(domain: {self.auth0_domain}, cache TTL: {cache_ttl}s)"
        )

    # ── Public API ─────────────────────────────────────────────────────────

    async def get_token(self, secret_name: Optional[str] = None) -> str:
        """
        Get Auth0 access token with caching (async).

        Args:
            secret_name: AWS Secrets Manager key holding client_id/client_secret.
                         Falls back to AUTH0_SECRET_NAME env var if not provided.

        Returns:
            Access token string.

        Raises:
            Exception: If token retrieval fails.
        """
        effective_secret = secret_name or self.secret_name

        # Check cache first (keyed by secret name)
        if not self.force_refresh and effective_secret in self._token_cache:
            token, timestamp = self._token_cache[effective_secret]
            cache_age = time.time() - timestamp
            if cache_age < self.cache_ttl:
                logger.debug(f"Using cached Auth0 token for '{effective_secret}' (age: {cache_age:.1f}s)")
                return token
            logger.info(f"Auth0 token cache expired for '{effective_secret}' (age: {cache_age:.1f}s)")
            del self._token_cache[effective_secret]

        # Fetch new token
        logger.info(f"Fetching new Auth0 token (secret: {effective_secret})...")
        try:
            credentials = await self._get_credentials(effective_secret)
            token = await self._request_token(credentials)
            self._token_cache[effective_secret] = (token, time.time())
            logger.info("Auth0 token fetched and cached successfully")
            return token
        except Exception as e:
            logger.exception("Failed to get Auth0 token", **error_log_fields(e, default_code=ErrorCode.TOKEN_EXCHANGE_FAILED))
            raise

    def clear_cache(self):
        """Clear the token cache."""
        self._token_cache = {}
        logger.info("Auth0 token cache cleared")

    # ── Private helpers ────────────────────────────────────────────────────

    async def _get_credentials(self, secret_name: str) -> Dict[str, str]:
        """Fetch client_id / client_secret from AWS Secrets Manager."""
        secret = await self.secrets_manager.get_secret_async(secret_name)

        # Case-insensitive lookup
        secret_lower = {k.lower(): v for k, v in secret.items()}

        if "client_id" not in secret_lower:
            raise ValueError(
                f"Secret '{secret_name}' must contain 'client_id'. "
                f"Available keys: {list(secret.keys())}"
            )
        if "client_secret" not in secret_lower:
            raise ValueError(
                f"Secret '{secret_name}' must contain 'client_secret'. "
                f"Available keys: {list(secret.keys())}"
            )

        return {
            "client_id": secret_lower["client_id"],
            "client_secret": secret_lower["client_secret"],
        }

    async def _request_token(self, credentials: Dict[str, str]) -> str:
        """POST to Auth0 /oauth/token to get an access token."""
        url = f"https://{self.auth0_domain}/oauth/token"

        payload = {
            "client_id": credentials["client_id"],
            "client_secret": credentials["client_secret"],
            "audience": self.audience,
            "grant_type": self.grant_type,
        }

        try:
            logger.debug(f"Requesting token from: {url}")
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url,
                    json=payload,
                    headers={"content-type": "application/json"},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as response:
                    response.raise_for_status()
                    data = await response.json()

            if "access_token" not in data:
                raise ValueError("Auth0 response does not contain access_token")

            return data["access_token"]

        except aiohttp.ClientError as e:
            logger.exception("Auth0 token request failed", **error_log_fields(e, default_code=ErrorCode.TOKEN_EXCHANGE_FAILED))
            raise
        except Exception as e:
            logger.exception("Error processing Auth0 response", **error_log_fields(e, default_code=ErrorCode.TOKEN_EXCHANGE_FAILED))
            raise
