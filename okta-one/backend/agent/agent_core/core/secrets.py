"""
AWS Secrets Manager - Retrieve secrets at runtime.

Responsibilities:
- Fetch secrets by name from AWS Secrets Manager
- Parse JSON secret strings into dicts
- Cache secrets to avoid repeated API calls
- Support both sync and async access patterns
"""
import json
import os
from observability import get_logger
import asyncio
import boto3
from botocore.exceptions import ClientError
from typing import Dict, Any, Optional
from urllib.parse import parse_qsl, unquote, urlparse

from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.utils.env import env_bool

logger = get_logger(__name__)

_VALID_DB_URI_SCHEMES = ("postgresql", "postgres")


def _parse_database_uri(uri: str) -> Dict[str, Any]:
    """
    Parse a PostgreSQL connection URI into a kwargs dict consumed by
    `psycopg.conninfo.make_conninfo()` (which DatabaseManager calls).

    Expected form: `postgresql://user:pass@host:port/dbname[?key=value&...]`

    Behavior:
      - Scheme MUST be `postgresql` or `postgres`; anything else raises
        EnvironmentError to avoid silently accepting a malformed URI.
      - Hostname MUST be present; an empty host would cause psycopg to fall
        back to a local Unix socket connection, which is almost never what
        the deployed pod intends.
      - Invalid integer ports raise EnvironmentError (urlparse would
        otherwise raise ValueError on `.port` access).
      - URL-encoded user/password (passwords with `@`, `#`, `%`, etc.) are
        decoded.
      - Query-string parameters (e.g. `sslmode=require`,
        `connect_timeout=5`) are passed through to `make_conninfo` as
        kwargs so connection-tuning options aren't silently lost.
      - dbname is optional in the URI; if absent, the consumer falls back
        to user (then "postgres") via the existing
        `creds.get("dbname", creds.get("username", "postgres"))` path.

    Returns the kwargs dict; callers should drop None values before passing
    to make_conninfo.
    """
    parsed = urlparse(uri)
    if parsed.scheme not in _VALID_DB_URI_SCHEMES:
        raise EnvironmentError(
            f"DATABASE_URI scheme {parsed.scheme!r} is not supported; "
            f"expected one of {_VALID_DB_URI_SCHEMES}"
        )

    try:
        port = parsed.port
    except ValueError as e:
        raise EnvironmentError(f"DATABASE_URI port is not a valid integer: {e}") from e

    if not parsed.hostname:
        raise EnvironmentError(
            "DATABASE_URI must include a hostname; got URI with empty host "
            "(would fall back to a local socket connection)."
        )

    creds: Dict[str, Any] = {
        "host": parsed.hostname,
        "port": port if port is not None else 5432,
        "user": unquote(parsed.username) if parsed.username else None,
        "password": unquote(parsed.password) if parsed.password else None,
        "dbname": (parsed.path.lstrip("/") or None) if parsed.path else None,
    }

    # Pass query-string parameters through to psycopg (e.g. sslmode,
    # connect_timeout). keep_blank_values=False drops empty values; later
    # entries override earlier ones for repeated keys (psycopg behavior).
    for key, value in parse_qsl(parsed.query, keep_blank_values=False):
        creds[key] = value

    return creds


class SecretsManager:
    """AWS Secrets Manager client with caching."""

    def __init__(self, region_name: Optional[str] = None):
        self.region_name = region_name or os.getenv("AWS_REGION", "us-west-2")
        self._client = None
        self._cache: Dict[str, Any] = {}
        logger.info(f"SecretsManager initialized (region: {self.region_name})")

    @property
    def client(self):
        """Lazy-load the synchronous boto3 client."""
        if self._client is None:
            self._client = boto3.client(
                service_name="secretsmanager",
                region_name=self.region_name,
            )
        return self._client

    def get_secret(self, secret_name: str) -> Dict[str, Any]:
        """
        Get secret from AWS Secrets Manager (synchronous, cached).

        Args:
            secret_name: Name or ARN of the secret to retrieve

        Returns:
            Dict containing the secret values
        """
        if secret_name in self._cache:
            return self._cache[secret_name]

        try:
            response = self.client.get_secret_value(SecretId=secret_name)

            if "SecretString" in response:
                secret = json.loads(response["SecretString"])
                self._cache[secret_name] = secret
                logger.debug(f"Secret '{secret_name}' retrieved and cached")
                return secret
            else:
                raise ValueError(f"Secret '{secret_name}' does not contain SecretString")

        except ClientError as e:
            aws_error_code = e.response["Error"]["Code"]
            logger.exception(
                "AWS Secrets Manager error",
                aws_error_code=aws_error_code,
                **error_log_fields(e, default_code=ErrorCode.SECRET_FETCH_FAILED),
            )
            raise
        except json.JSONDecodeError as e:
            logger.exception(
                "Failed to parse secret as JSON",
                secret_name=secret_name,
                **error_log_fields(e, default_code=ErrorCode.SECRET_FETCH_FAILED),
            )
            raise

    async def get_secret_async(self, secret_name: str) -> Dict[str, Any]:
        """Non-blocking wrapper around get_secret using asyncio.to_thread."""
        return await asyncio.to_thread(self.get_secret, secret_name)

    def get_openai_api_key(self) -> str:
        """
        Get OpenAI API key from Secrets Manager and set in environment.

        Uses the SECRET_NAME env var (e.g. "OpenAI_APIKey") to look up the
        secret in AWS Secrets Manager.  Falls back to OPENAI_API_KEY env var
        if Secrets Manager is unavailable.

        Mirrors react_agent's SecretsManager.get_openai_api_key().

        Returns:
            OpenAI API key string
        """
        # SECRET_NAME is what both .env files use; OPENAI_SECRET_NAME for compat
        secret_name = (
            os.getenv("SECRET_NAME")
            or os.getenv("OPENAI_SECRET_NAME")
        )

        try:
            if not secret_name:
                logger.warning("Neither SECRET_NAME nor OPENAI_SECRET_NAME set — skipping Secrets Manager")
                return os.environ.get("OPENAI_API_KEY", "")

            logger.info(f"Retrieving OpenAI API key from Secrets Manager: {secret_name}")
            secret = self.get_secret(secret_name)

            # The secret may store the key under 'SecretString' or 'OPENAI_API_KEY'
            api_key = (
                secret.get("SecretString", "")
                or secret.get("OPENAI_API_KEY", "")
                or secret.get("api_key", "")
            )
            if api_key:
                os.environ["OPENAI_API_KEY"] = api_key
                logger.info("OpenAI API key loaded from Secrets Manager and set in environment")
            else:
                logger.warning("OpenAI secret found but no API key extracted")
                api_key = os.environ.get("OPENAI_API_KEY", "")

            return api_key

        except Exception as e:
            logger.exception("Failed to retrieve OpenAI API key from Secrets Manager", **error_log_fields(e, default_code=ErrorCode.SECRET_FETCH_FAILED))
            api_key = os.environ.get("OPENAI_API_KEY", "")
            if api_key:
                logger.info("Using OpenAI API key from environment variable (fallback)")
            return api_key

    def get_database_credentials(self, secret_name: Optional[str] = None) -> dict:
        """
        Fetch DB credentials and return a psycopg3-compatible dict.

        Resolution order:
          1. USE_LOCAL_DB=1                  → LOCAL_DB_* env vars (dev only)
          2. DATABASE_URI env var present    → parse the URI
                                                (preferred when running on
                                                 the platform — the deployment
                                                 chart materialises a single
                                                 SM-sourced connection URL)
          3. Fallback: DB_SECRET_NAME (or `secret_name` arg) + DB_HOST + DB_PORT
                                                (legacy path — split fields
                                                 in SM, host/port from env)

        Args:
            secret_name: Name of the DB secret (falls back to DB_SECRET_NAME env var).
                         Ignored when DATABASE_URI is set.

        Returns:
            { host, port, user, password, dbname }
        """
        # 1. Local dev shortcut: bypass AWS Secrets Manager when USE_LOCAL_DB is set.
        if env_bool("USE_LOCAL_DB"):
            _env = os.getenv("ENVIRONMENT", "local")
            if _env in ("prod", "uat"):
                raise EnvironmentError(
                    f"USE_LOCAL_DB=1 is not allowed in ENVIRONMENT={_env}. "
                    "This flag bypasses AWS Secrets Manager and must only be used locally."
                )
            return {
                "host": os.getenv("LOCAL_DB_HOST", "localhost"),
                "port": int(os.getenv("LOCAL_DB_PORT", "5433")),
                "user": os.getenv("LOCAL_DB_USER", "agent"),
                "password": os.getenv("LOCAL_DB_PASS", "localdev"),
                "dbname": os.getenv("LOCAL_DB_NAME", "agent"),
            }

        # 2. Platform deploy path: a single DATABASE_URI is sourced from the
        #    deployment's Secrets Manager entry and projected into the pod.
    
        database_uri = os.getenv("APP_DATABASE_URI") or os.getenv("DATABASE_URI")
        # when using `langgraph dev` it injects a DATABASE_URI as :memory: which should
        # be ignored if DB_SECRET_NAME is set or passed in as an arg, since that's the intended dev path in that case
        if database_uri and database_uri != ':memory:':
            return _parse_database_uri(database_uri)

        # 3. Legacy path: separate DB_SECRET_NAME + DB_HOST + DB_PORT.
        if not secret_name:
            secret_name = os.getenv("DB_SECRET_NAME")
            if not secret_name:
                raise EnvironmentError(
                    "Database connection is not configured. Set DATABASE_URI "
                    "(preferred) or DB_SECRET_NAME + DB_HOST [+ DB_PORT]."
                )

        creds = self.get_secret(secret_name)

        return {
            "host": os.getenv("DB_HOST"),
            "port": int(os.getenv("DB_PORT", "5432")),
            "user": creds.get("username"),
            "password": creds.get("password"),
            "dbname": creds.get("dbname", creds.get("username", "postgres")),
        }
