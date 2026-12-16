"""
Auth0 Token Manager with AWS Secrets Manager integration and caching.
"""
import os
import logging
import time
import aiohttp
from typing import Optional, Dict
from ..core.secrets import SecretsManager

logger = logging.getLogger(__name__)


class Auth0TokenManager:
    """Manages Auth0 tokens with caching and AWS Secrets Manager integration."""

    def __init__(self, cache_ttl: int = 3300):
        """
        Initialize Auth0 Token Manager.

        Args:
            secret_name: AWS Secrets Manager secret name containing client_id and client_secret
            region_name: AWS region (default: us-west-2)
            cache_ttl: Cache time-to-live in seconds (default: 3300 = 55 minutes, tokens expire at 60)
        """
        self.secret_name = os.getenv("AUTH0_SECRET_NAME", "mcp-servers-auth0-client-credentials")
        self.cache_ttl = cache_ttl

        # Token cache: (token, timestamp)
        self._token_cache: Optional[tuple[str, float]] = None

        # Auth0 configuration from environment
        self.auth0_domain = os.getenv("AUTH0_DOMAIN", "bt-integration-services.us.auth0.com")
        self.audience = os.getenv("AUTH0_AUDIENCE", "https://api.okta-mcp-servers.com")
        self.grant_type = os.getenv("AUTH0_GRANT_TYPE", "client_credentials")
        # Force refresh if needed
        self.force_refresh = os.getenv("AUTH0_FORCE_REFRESH", "false").lower() == "true"
        self.region_name = os.getenv("AWS_REGION", "us-west-2")
        # Secret Manager Service
        self.secret_manager = SecretsManager(region_name=self.region_name)
        
        logger.info(f"Auth0 Token Manager initialized (domain: {self.auth0_domain}, cache TTL: {cache_ttl}s)")

    async def get_token(self) -> str:
        """
        Get Auth0 access token with caching (async).

        Returns:
            Access token string

        Raises:
            Exception: If token retrieval fails
        """
        # Check cache first
        if not self.force_refresh and self._token_cache:
            token, timestamp = self._token_cache
            cache_age = time.time() - timestamp
            if cache_age < self.cache_ttl:
                logger.debug(f"Using cached Auth0 token (age: {cache_age:.1f}s)")
                return token
            else:
                logger.info(f"Auth0 token cache expired (age: {cache_age:.1f}s)")
                self._token_cache = None

        # Fetch new token
        logger.info("Fetching new Auth0 token...")
        try:
            # Get credentials from AWS Secrets Manager
            credentials = await self._get_credentials()

            # Request token from Auth0
            token = await self._request_token(credentials)

            # Cache the token
            self._token_cache = (token, time.time())
            logger.info("Auth0 token fetched and cached successfully")

            return token

        except Exception as e:
            logger.error(f"Failed to get Auth0 token: {e}", exc_info=True)
            raise

    def clear_cache(self):
        """Clear the token cache."""
        self._token_cache = None
        logger.info("Auth0 token cache cleared")

    async def _get_credentials(self) -> Dict[str, str]:
        """
        Get Auth0 credentials from AWS Secrets Manager (async).

        Returns:
            Dict with 'client_id' and 'client_secret'

        Raises:
            Exception: If secret retrieval fails or validation fails
        """
        secret = await self.secret_manager.get_secret_async(self.secret_name)

        # Create case-insensitive lookup
        secret_lower = {k.lower(): v for k, v in secret.items()}
        
        # Validate and extract required fields (case-insensitive)
        if 'client_id' not in secret_lower:
            raise ValueError(
                f"Secret '{self.secret_name}' must contain 'client_id' (case-insensitive). "
                f"Available keys: {list(secret.keys())}"
            )
        
        if 'client_secret' not in secret_lower:
            raise ValueError(
                f"Secret '{self.secret_name}' must contain 'client_secret' (case-insensitive). "
                f"Available keys: {list(secret.keys())}"
            )

        return {
            'client_id': secret_lower['client_id'],
            'client_secret': secret_lower['client_secret']
        }

    async def _request_token(self, credentials: Dict[str, str]) -> str:
        """
        Request access token from Auth0 (async).

        Args:
            credentials: Dict with 'client_id' and 'client_secret'

        Returns:
            Access token string

        Raises:
            Exception: If token request fails
        """
        url = f"https://{self.auth0_domain}/oauth/token"

        payload = {
            "client_id": credentials['client_id'],
            "client_secret": credentials['client_secret'],
            "audience": self.audience,
            "grant_type": self.grant_type
        }

        headers = {
            "content-type": "application/json"
        }

        try:
            logger.debug(f"Requesting token from: {url}")
            
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    response.raise_for_status()
                    data = await response.json()

            if 'access_token' not in data:
                raise ValueError("Response does not contain access_token")

            return data['access_token']

        except aiohttp.ClientError as e:
            logger.error(f"Auth0 token request failed: {e}")
            raise
        except Exception as e:
            logger.error(f"Error processing Auth0 response: {e}")
            raise