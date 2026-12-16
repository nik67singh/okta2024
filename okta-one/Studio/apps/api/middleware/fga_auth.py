"""
FGA (Fine-Grained Authorization) client infrastructure for Open Agent Platform.

Provides the OAP and UDP FGA client/config plumbing (OAuth2 token exchange, `check` /
`list-objects` calls against OpenFGA). `query_fga_user_permissions`, `get_fga_config`, and
`get_fga_access_token` back `fga_manager.py`'s CLI; `get_udp_fga_client`/`get_udp_fga_config`
back `rag/routes.py`'s per-user RAG access checks.
"""

import os
import json
import boto3
import httpx
from datetime import datetime, timedelta
from typing import Dict, Optional, Set
from functools import lru_cache
from fastapi import HTTPException
from observability import get_logger

logger = get_logger(__name__)


class FgaConfig:
    """FGA configuration for a service."""

    def __init__(self, api_url: str, store_id: str, client_id: str, client_secret: str,
                 api_issuer: str = "auth.fga.dev", api_audience: Optional[str] = None):
        """Initialize FGA config.

        Args:
            api_url: FGA API URL (trimmed, https:// scheme added if missing)
            store_id: FGA store ID
            client_id: OAuth2 client ID
            client_secret: OAuth2 client secret
            api_issuer: OAuth2 issuer (default: auth.fga.dev)
            api_audience: OAuth2 audience (default: https://api.us1.fga.dev/)
        """
        # Normalize api_url: trim whitespace, add https:// if missing
        normalized_url = api_url.strip()
        if not normalized_url.startswith(('http://', 'https://')):
            normalized_url = f"https://{normalized_url}"
        self.api_url = normalized_url.rstrip('/')

        self.store_id = store_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.api_issuer = api_issuer
        self.api_audience = api_audience or "https://api.us1.fga.dev/"

    def to_dict(self) -> Dict[str, str]:
        """Convert to dictionary."""
        return {
            "api_url": self.api_url,
            "store_id": self.store_id,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "api_issuer": self.api_issuer,
            "api_audience": self.api_audience
        }


class FgaClient:
    """Generic FGA client for authorization checks."""

    def __init__(self, config: FgaConfig):
        """Initialize FGA client with config.

        Args:
            config: FgaConfig instance
        """
        self.config = config
        self._access_token: Optional[str] = None
        self._token_expiry: Optional[datetime] = None

    async def check(self, user: str, relation: str, object_id: str) -> bool:
        """Check if user has a relation on an object.

        Args:
            user: User identifier (e.g., "user:email@example.com")
            relation: Relation name (e.g., "can_read")
            object_id: Object identifier (e.g., "document:123")

        Returns:
            True if user has the relation, False otherwise

        Raises:
            HTTPException: 502 if FGA service error
        """
        try:
            access_token = await self._get_access_token()
            check_url = f"{self.config.api_url}/stores/{self.config.store_id}/check"

            verify_ssl = os.environ.get("FGA_VERIFY_SSL", "true").lower() != "false"
            async with httpx.AsyncClient(timeout=10.0, verify=verify_ssl) as client:
                response = await client.post(
                    check_url,
                    json={
                        "tuple_key": {
                            "user": user,
                            "relation": relation,
                            "object": object_id
                        }
                    },
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json"
                    }
                )

            if response.status_code != 200:
                logger.error("fga_check_failed", status_code=response.status_code)
                raise HTTPException(status_code=502, detail="FGA check failed")

            return response.json().get("allowed", False)

        except HTTPException:
            raise
        except Exception as e:
            logger.error("fga_check_error", error=str(e))
            raise HTTPException(status_code=502, detail="FGA check failed")

    async def _get_access_token(self) -> str:
        """Get OAuth2 access token using client credentials flow (cached with expiry)."""
        # Return cached token if still valid (with 10s buffer)
        if self._access_token and self._token_expiry and datetime.now() < (self._token_expiry - timedelta(seconds=10)):
            return self._access_token

        token_url = f"https://{self.config.api_issuer}/oauth/token"
        verify_ssl = os.environ.get("FGA_VERIFY_SSL", "true").lower() != "false"

        async with httpx.AsyncClient(timeout=10.0, verify=verify_ssl) as client:
            response = await client.post(
                token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                    "audience": self.config.api_audience
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )

        if response.status_code != 200:
            logger.error("fga_token_request_failed", status_code=response.status_code)
            raise HTTPException(status_code=502, detail="FGA check failed")

        token_data = response.json()
        self._access_token = token_data.get("access_token")
        if not self._access_token:
            logger.error("fga_token_response_missing_access_token")
            raise HTTPException(status_code=502, detail="FGA check failed")

        # Set expiry based on expires_in (default 1 hour if not provided)
        expires_in = token_data.get("expires_in", 3600)
        self._token_expiry = datetime.now() + timedelta(seconds=expires_in)

        return self._access_token


def _load_oap_fga_config() -> Optional[FgaConfig]:
    """Load OAP FGA config from environment or AWS Secrets Manager. Returns None if not configured."""
    try:
        # Check environment variables first
        if all(key in os.environ for key in ['FGA_API_URL', 'FGA_STORE_ID', 'FGA_CLIENT_ID', 'FGA_CLIENT_SECRET']):
            logger.info("fga_config_loaded", scope="oap", source="env")
            return FgaConfig(
                api_url=os.environ['FGA_API_URL'],
                store_id=os.environ['FGA_STORE_ID'],
                client_id=os.environ['FGA_CLIENT_ID'],
                client_secret=os.environ['FGA_CLIENT_SECRET'],
                api_issuer=os.environ.get('FGA_API_ISSUER', 'auth.fga.dev'),
                api_audience=os.environ.get('FGA_API_AUDIENCE', 'https://api.us1.fga.dev/')
            )

        # Try AWS Secrets Manager for backward compatibility
        try:
            secret_name = os.environ.get("FGA_SECRET_NAME", "ai_generic_slack_fga_secrets")
            region = os.environ.get("AWS_REGION", "us-west-2")

            session = boto3.session.Session()
            client = session.client(service_name='secretsmanager', region_name=region)
            response = client.get_secret_value(SecretId=secret_name)
            secret = json.loads(response['SecretString'])

            logger.info("fga_config_loaded", scope="oap", source="secrets_manager", secret_name=secret_name)
            return FgaConfig(
                api_url=secret['api_url'],
                store_id=secret['store_id'],
                client_id=secret['client_id'],
                client_secret=secret['client_secret'],
                api_issuer=secret.get('api_issuer', 'auth.fga.dev'),
                api_audience=secret.get('api_audience', 'https://api.us1.fga.dev/')
            )
        except Exception as aws_error:
            logger.debug("fga_config_not_found_in_secrets_manager", scope="oap", error=str(aws_error))
            return None

    except Exception as e:
        logger.error("fga_config_load_failed", scope="oap", error=str(e))
        return None


def _load_udp_fga_config() -> Optional[FgaConfig]:
    """Load UDP FGA config from environment. Returns None if not configured."""
    try:
        if all(key in os.environ for key in ['UDP_FGA_API_URL', 'UDP_FGA_STORE_ID', 'UDP_FGA_CLIENT_ID', 'UDP_FGA_CLIENT_SECRET']):
            logger.info("fga_config_loaded", scope="udp", source="env")
            return FgaConfig(
                api_url=os.environ['UDP_FGA_API_URL'],
                store_id=os.environ['UDP_FGA_STORE_ID'],
                client_id=os.environ['UDP_FGA_CLIENT_ID'],
                client_secret=os.environ['UDP_FGA_CLIENT_SECRET'],
                api_issuer=os.environ.get('UDP_FGA_API_ISSUER', 'auth.fga.dev'),
                api_audience=os.environ.get('UDP_FGA_API_AUDIENCE', 'https://api.us1.fga.dev/')
            )

        logger.debug("fga_config_not_found_in_env", scope="udp")
        return None

    except Exception as e:
        logger.error("fga_config_load_failed", scope="udp", error=str(e))
        return None


# Singleton instances (lazy loaded to avoid errors when not configured)
_oap_fga_config: Optional[FgaConfig] = None
_udp_fga_config: Optional[FgaConfig] = None
_udp_fga_client: Optional[FgaClient] = None


def get_fga_config() -> Dict[str, str]:
    """Get OAP FGA config as dict (lazy loaded). For backward compatibility."""
    global _oap_fga_config
    if _oap_fga_config is None:
        _oap_fga_config = _load_oap_fga_config()
        if _oap_fga_config is None:
            raise ValueError("OAP FGA config not configured")
    return _oap_fga_config.to_dict()


def get_udp_fga_config() -> FgaConfig:
    """Get UDP FGA config instance for dependency injection (lazy loaded)."""
    global _udp_fga_config
    if _udp_fga_config is None:
        _udp_fga_config = _load_udp_fga_config()
        if _udp_fga_config is None:
            raise ValueError("UDP FGA config not configured")
    return _udp_fga_config


def get_udp_fga_client() -> FgaClient:
    """Get UDP FGA client instance (singleton, lazy loaded, token cached and reused)."""
    global _udp_fga_client
    if _udp_fga_client is None:
        config = get_udp_fga_config()
        _udp_fga_client = FgaClient(config)
    return _udp_fga_client


async def get_fga_access_token() -> str:
    """
    Get OAuth2 access token for OpenFGA API using client credentials flow.
    
    Returns:
        Access token string
    """
    config = get_fga_config()
    
    token_url = f"https://{config['api_issuer']}/oauth/token"
    
    # For local development, allow disabling SSL verification if needed
    verify_ssl = os.environ.get("FGA_VERIFY_SSL", "true").lower() != "false"
    
    async with httpx.AsyncClient(verify=verify_ssl) as client:
        response = await client.post(
            token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "audience": config.get("api_audience", config["api_url"])
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        
        if response.status_code != 200:
            logger.error("fga_token_request_failed", status_code=response.status_code, response_text=response.text)
            raise Exception(f"FGA token request failed: {response.status_code}")
        
        token_data = response.json()
        return token_data["access_token"]


async def query_fga_user_permissions(user_email: str) -> Set[str]:
    """
    Query OpenFGA to get list of agent IDs this user can access.
    
    OpenFGA tuple format: user:{email} can_access slack_app:{agent_id}
    
    Args:
        user_email: User's email from Auth0 JWT
        
    Returns:
        Set of agent_id UUIDs the user can access
    """
    config = get_fga_config()
    access_token = await get_fga_access_token()
    
    list_objects_url = f"{config['api_url']}/stores/{config['store_id']}/list-objects"
    
    # For local development, allow disabling SSL verification if needed
    verify_ssl = os.environ.get("FGA_VERIFY_SSL", "true").lower() != "false"
    
    async with httpx.AsyncClient(verify=verify_ssl) as client:
        response = await client.post(
            list_objects_url,
            json={
                "type": "slack_app",
                "relation": "can_access",
                "user": f"user:{user_email}"
            },
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            }
        )
        
        if response.status_code != 200:
            logger.error("fga_list_objects_failed", status_code=response.status_code, response_text=response.text)
            # Return empty set on error (deny access)
            return set()
        
        data = response.json()
        
        # Extract agent IDs from objects like "slack_app:{uuid}"
        agent_ids = set()
        for obj in data.get("objects", []):
            if obj.startswith("slack_app:"):
                agent_id = obj.split(":", 1)[1]
                agent_ids.add(agent_id)
        
        logger.info("fga_user_access_resolved", user_email=user_email, agent_count=len(agent_ids))
        return agent_ids

