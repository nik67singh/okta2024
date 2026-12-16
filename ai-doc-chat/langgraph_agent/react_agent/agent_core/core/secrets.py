"""
AWS Secrets Manager integration with both sync and async support.
"""
import json
import logging
import asyncio
import os
import boto3
from botocore.exceptions import ClientError
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class SecretsManager:
    """AWS Secrets Manager client with both synchronous and asynchronous methods."""

    def __init__(self, region_name: str = "us-west-2"):
        """
        Initialize Secrets Manager client.

        Args:
            region_name: AWS region name (default: us-west-2)
        """
        self.region_name = region_name
        
        # Lazy initialization for sync client (only created when needed)
        self._client = None
        
        logger.info(f"SecretsManager initialized (region: {region_name})")

    @property
    def client(self):
        """Lazy-load the synchronous boto3 client."""
        if self._client is None:
            logger.debug("Creating synchronous boto3 Secrets Manager client")
            session = boto3.Session()
            self._client = session.client(
                service_name='secretsmanager',
                region_name=self.region_name
            )
        return self._client

    def get_secret(self, secret_name: str) -> Dict[str, Any]:
        """
        Get secret from AWS Secrets Manager (synchronous).

        Args:
            secret_name: Name of the secret to retrieve

        Returns:
            Dict containing the secret values

        Raises:
            Exception: If secret retrieval or parsing fails
        """
        try:
            logger.debug(f"Retrieving secret (sync): {secret_name}")
            response = self.client.get_secret_value(SecretId=secret_name)

            # Parse secret string
            if 'SecretString' in response:
                secret = json.loads(response['SecretString'])
                logger.debug(f"Secret '{secret_name}' retrieved successfully (sync)")
                return secret
            else:
                raise ValueError(f"Secret '{secret_name}' does not contain SecretString")

        except ClientError as e:
            error_code = e.response['Error']['Code']
            logger.error(f"AWS Secrets Manager error (sync, {error_code}): {e}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse secret '{secret_name}' as JSON (sync): {e}")
            raise
        except Exception as e:
            logger.error(f"Error retrieving secret '{secret_name}' (sync): {e}")
            raise

    async def get_secret_async(self, secret_name: str) -> Dict[str, Any]:
        """
        Get secret from AWS Secrets Manager (asynchronous).
        
        Uses asyncio.to_thread() to run the synchronous boto3 call in a thread pool,
        preventing blocking of the event loop.

        Args:
            secret_name: Name of the secret to retrieve

        Returns:
            Dict containing the secret values

        Raises:
            Exception: If secret retrieval or parsing fails
        """
        try:
            logger.debug(f"Retrieving secret (async): {secret_name}")
            
            # Run the blocking boto3 call in a thread pool
            response = await asyncio.to_thread(
                self._get_secret_sync_internal,
                secret_name
            )
            
            return response

        except Exception as e:
            logger.error(f"Error retrieving secret '{secret_name}' (async): {e}")
            raise

    def _get_secret_sync_internal(self, secret_name: str) -> Dict[str, Any]:
        """
        Internal method to get secret synchronously.
        This is called by get_secret_async() via asyncio.to_thread().

        Args:
            secret_name: Name of the secret to retrieve

        Returns:
            Dict containing the secret values

        Raises:
            Exception: If secret retrieval or parsing fails
        """
        try:
            # Create a client for this thread if needed
            session = boto3.Session()
            client = session.client(
                service_name='secretsmanager',
                region_name=self.region_name
            )
            
            response = client.get_secret_value(SecretId=secret_name)

            # Parse secret string
            if 'SecretString' in response:
                secret = json.loads(response['SecretString'])
                logger.debug(f"Secret '{secret_name}' retrieved successfully (async)")
                return secret
            else:
                raise ValueError(f"Secret '{secret_name}' does not contain SecretString")

        except ClientError as e:
            error_code = e.response['Error']['Code']
            logger.error(f"AWS Secrets Manager error (async, {error_code}): {e}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse secret '{secret_name}' as JSON (async): {e}")
            raise


    def get_database_credentials(self, secret_name: Optional[str] = None) -> Dict[str, str]:
        """
        Get database connection parameters from Secrets Manager.

        Args:
            secret_name: Name of the database secret (uses env var if not provided)

        Returns:
            Dict with database connection parameters
        """
        if not secret_name:
            # Try environment variable first
            secret_name = os.environ.get("DB_SECRET_NAME")

            # Check if using local database (DB_SECRET_NAME explicitly set to empty or "local")
            if secret_name == "" or secret_name == "local":
                logger.info("Using local database configuration (DB_SECRET_NAME is empty/local)")
                return {
                    "host": os.environ.get("DB_HOST", "localhost"),
                    "port": int(os.environ.get("DB_PORT", "5432")),
                    "user": os.environ.get("DB_USER", "postgres"),
                    "password": os.environ.get("DB_PASSWORD", ""),
                    "database": os.environ.get("DB_NAME", "langgraph_test")
                }

            # Fallback to hardcoded ARN for backward compatibility
            if not secret_name:
                secret_name = "arn:aws:secretsmanager:us-west-2:050752611625:secret:rds!db-5e1b32b8-4e31-4964-8277-6598734b4812-M5M1Bd"
                logger.warning("Using hardcoded database secret ARN. Set DB_SECRET_NAME environment variable.")

        creds = self.get_secret(secret_name)

        return {
            "host": os.environ.get("DB_HOST", "langgraph-config-db.c3wmgeasolxo.us-west-2.rds.amazonaws.com"),
            "port": int(os.environ.get("DB_PORT", "5432")),
            "user": creds.get('username'),
            "password": creds.get('password'),
            "database": creds.get('dbname', creds.get('username', 'postgres'))
        }

    def get_api_key(self, key_name: str, secret_name: Optional[str] = None) -> str:
        """
        Get API key from Secrets Manager.

        Args:
            key_name: Name of the key in the secret (e.g., 'openai_api_key')
            secret_name: Name of the secret containing API keys

        Returns:
            API key string
        """
        if not secret_name:
            secret_name = os.environ.get("API_KEYS_SECRET_NAME", "api-keys-prod")

        try:
            secret = self.get_secret(secret_name)
            return secret.get(key_name, "")
        except Exception as e:
            logger.warning(f"Failed to retrieve API key {key_name}: {e}")
            # Fallback to environment variable
            return os.environ.get(key_name.upper(), "")

    def get_openai_api_key(self) -> str:
        """
        Get OpenAI API key from Secrets Manager and set in environment.

        Uses the OpenAI_APIKey secret which is required by LangSmith and OpenAI SDK.

        Returns:
            OpenAI API key string
        """
        secret_name = os.environ.get("OPENAI_SECRET_NAME")

        try:
            logger.info(f"Retrieving OpenAI API key from Secrets Manager: {secret_name}")
            secret = self.get_secret(secret_name)

            # The secret contains the API key directly as a JSON string
            api_key = secret.get('SecretString', '')
            if not api_key:
                logger.warning("OpenAI_APIKey not found in secret, checking environment variable")
                api_key = os.environ.get("OPENAI_API_KEY", "")
            else:
                # Set in environment for LangSmith and OpenAI SDK
                os.environ["OPENAI_API_KEY"] = api_key
                logger.info("OpenAI API key set in environment")

            return api_key

        except Exception as e:
            logger.error(f"Failed to retrieve OpenAI API key from Secrets Manager: {e}")
            # Fallback to environment variable
            api_key = os.environ.get("OPENAI_API_KEY", "")
            if api_key:
                logger.info("Using OpenAI API key from environment variable")
            return api_key
