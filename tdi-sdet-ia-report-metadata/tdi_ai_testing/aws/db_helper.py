"""
DB Helper — Reusable context-manager wrapper around AWS RDS connections.

Provides a ``DBContext`` context manager that opens a SQLAlchemy connection on
entry and closes it automatically on exit, along with ``fetch_one``,
``fetch_all``, and ``execute_query`` helpers that enforce parameterized queries.

Credential / connection resolution order
----------------------------------------
1. ``load_dotenv(config/.env)`` is called to read local environment variables.
2. If ``DB_SECRET_NAME`` is set, **all** connection fields are resolved from a
   single AWS Secrets Manager secret (host, port, dbname, username, password).
   Individual env vars (``DB_HOST``, ``DB_USER``, etc.) act as fallbacks for
   any keys absent from the secret.
3. ``DB_PASSWORD`` env var is used as a password fallback when no secret is set
   (convenient for local dev without AWS access).
4. Code-level ``overrides`` dict can override any setting at call time.

Minimal configuration (recommended for AWS / CI)
-------------------------------------------------
Set only ``DB_SECRET_NAME`` — everything else is read from the secret::

    DB_SECRET_NAME=TestCredentials_Template_vdaoTest

Expected secret JSON keys (RDS-standard naming)
------------------------------------------------
::

    {
      "host":     "<rds-endpoint>",
      "port":     5432,
      "dbname":   "postgres",
      "username": "<db-user>",
      "password": "<db-password>"
    }

Any subset of keys is accepted — missing keys fall back to env vars / defaults.

Connection settings read from environment (fallbacks)
------------------------------------------------------
``DB_HOST``, ``DB_PORT``, ``DB_NAME``, ``DB_USER``, ``DB_DRIVER``,
``DB_SECRET_NAME``, ``DB_PASSWORD``, ``Region`` / ``AWS_REGION``,
``AwsSSOProfileName`` / ``AWS_PROFILE``.

Usage::

    from tdi_ai_testing.aws.db_helper import DBContext

    with DBContext() as db:
        version = db.fetch_one("SELECT version()")
        rows    = db.fetch_all("SELECT id, name FROM users WHERE active = :active",
                               {"active": True})
        db.execute_query("UPDATE users SET name = :name WHERE id = :id",
                         {"name": "Alice", "id": 42})
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import boto3
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Repo-root .env path — same convention as s3_helper.py
# ---------------------------------------------------------------------------
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DOT_ENV_PATH = _REPO_ROOT / "config" / ".env"

# Default Postgres driver (psycopg2-binary)
_DEFAULT_DRIVER = "postgresql+psycopg2"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _mask(value: str) -> str:
    """Return a masked version of a sensitive string for safe logging."""
    if not value:
        return "(empty)"
    return value[:2] + "****"


def _resolve_fields_from_secret(
    secret_name: str,
    region: str,
    profile: Optional[str],
) -> Dict[str, Any]:
    """
    Fetch a Secrets Manager secret and return all recognised DB connection
    fields as a dict.  Unknown keys are ignored.

    Recognised secret JSON keys (RDS-standard naming)
    --------------------------------------------------
    ``host``, ``port``, ``dbname``, ``username``, ``password``

    Returns
    -------
    dict
        A dict with any of the keys ``host``, ``port``, ``dbname``,
        ``username``, ``password`` that were present in the secret.
        Missing keys are simply absent from the returned dict — callers
        should fall back to env vars for anything not returned.

    Raises
    ------
    ValueError
        If the secret contains no ``password`` field (the one truly required
        field — all others have sensible defaults).
    """
    logger.info("Resolving DB connection fields from Secrets Manager secret: %s", secret_name)
    session = (
        boto3.Session(profile_name=profile, region_name=region)
        if profile
        else boto3.Session(region_name=region)
    )
    client = session.client("secretsmanager")
    response = client.get_secret_value(SecretId=secret_name)
    secret_string = response.get("SecretString", "")

    try:
        data: Dict[str, Any] = json.loads(secret_string)
    except (json.JSONDecodeError, AttributeError):
        # Plain-text secret — treat the whole value as the password
        if not secret_string:
            raise ValueError(
                f"Secrets Manager secret '{secret_name}' is empty."
            )
        return {"password": secret_string}

    fields: Dict[str, Any] = {}

    # Host
    if host := data.get("host") or data.get("DB_HOST"):
        fields["host"] = host

    # Port — stored as int or string in the secret
    if port := data.get("port") or data.get("DB_PORT"):
        fields["port"] = int(port)

    # Database name
    if dbname := data.get("dbname") or data.get("dbInstanceIdentifier") or data.get("DB_NAME"):
        fields["dbname"] = dbname

    # Username
    if username := data.get("username") or data.get("user") or data.get("DB_USER"):
        fields["username"] = username

    # Password (required)
    password = (
        data.get("password")
        or data.get("Password")
        or data.get("DB_PASSWORD", "")
    )
    if not password:
        raise ValueError(
            f"Could not resolve 'password' key from Secrets Manager secret '{secret_name}'. "
            "Ensure the secret contains a 'password' key."
        )
    fields["password"] = password

    return fields


# ---------------------------------------------------------------------------
# DBContext
# ---------------------------------------------------------------------------

class DBContext:
    """
    Context-manager wrapper around an AWS RDS (PostgreSQL) connection.

    Opens a SQLAlchemy engine on instantiation and a connection on ``__enter__``;
    the connection is committed (or rolled back on error) and closed on ``__exit__``.

    Parameters
    ----------
    overrides : dict | None
        Optional runtime overrides.  Recognised keys mirror the environment
        variable names: ``DB_HOST``, ``DB_PORT``, ``DB_NAME``, ``DB_USER``,
        ``DB_PASSWORD``, ``DB_SECRET_NAME``, ``DB_DRIVER``,
        ``Region``, ``AwsSSOProfileName``.

        When ``DB_SECRET_NAME`` is provided (via env or overrides), all
        connection fields are resolved from that single Secrets Manager secret
        first.  Individual overrides / env vars take precedence over secret
        values for any field that is explicitly set.

    Example
    -------
    ::

        with DBContext() as db:
            row  = db.fetch_one("SELECT 1 AS ping")
            rows = db.fetch_all("SELECT * FROM users WHERE active = :active",
                                {"active": True})
            db.execute_query("DELETE FROM tmp_table WHERE age < :age", {"age": 0})
    """

    def __init__(self, overrides: Optional[Dict[str, Any]] = None) -> None:
        # 1. Load config/.env → environment variables (non-overriding)
        load_dotenv(dotenv_path=_DOT_ENV_PATH, override=False)

        ov = overrides or {}

        # 2. Resolve AWS / region settings first (needed for secret lookup)
        self.region: str = ov.get("Region") or os.getenv("Region") or os.getenv("AWS_REGION", "us-west-2")
        self.profile: Optional[str] = (
            ov.get("AwsSSOProfileName")
            or os.getenv("AwsSSOProfileName")
            or os.getenv("AWS_PROFILE")
        )
        self.secret_name: Optional[str] = ov.get("DB_SECRET_NAME") or os.getenv("DB_SECRET_NAME")

        # 3. Pull all available connection fields from Secrets Manager (if configured).
        #    Individual env vars / overrides take precedence over secret values.
        secret_fields: Dict[str, Any] = {}
        if self.secret_name:
            secret_fields = _resolve_fields_from_secret(
                secret_name=self.secret_name,
                region=self.region,
                profile=self.profile,
            )

        # 4. Build final settings: secret → env var → default (overrides win over all)
        self.host: str = (
            ov.get("DB_HOST")
            or os.getenv("DB_HOST")
            or secret_fields.get("host", "localhost")
        )
        self.port: int = int(
            ov.get("DB_PORT")
            or os.getenv("DB_PORT")
            or secret_fields.get("port", 5432)
        )
        self.db_name: str = (
            ov.get("DB_NAME")
            or os.getenv("DB_NAME")
            or secret_fields.get("dbname", "postgres")
        )
        self.user: str = (
            ov.get("DB_USER")
            or os.getenv("DB_USER")
            or secret_fields.get("username", "postgres")
        )
        self.driver: str = ov.get("DB_DRIVER") or os.getenv("DB_DRIVER", _DEFAULT_DRIVER)
        # Password: explicit override → env var → secret
        self._password_override: Optional[str] = (
            ov.get("DB_PASSWORD")
            or os.getenv("DB_PASSWORD")
            or secret_fields.get("password")
        )

        # 5. Build engine (deferred connection — opened in __enter__)
        self._engine: Engine = self._build_engine()
        self._conn: Optional[Connection] = None

    # ------------------------------------------------------------------
    # Engine factory
    # ------------------------------------------------------------------

    def _resolve_password(self) -> str:
        """Return the DB password already resolved during ``__init__``."""
        if self._password_override:
            logger.debug("Using password resolved from environment / Secrets Manager.")
            return self._password_override
        raise ValueError(
            "No database password configured. "
            "Set DB_SECRET_NAME (AWS Secrets Manager) or DB_PASSWORD (local dev)."
        )

    def _build_engine(self) -> Engine:
        """Create a SQLAlchemy engine from resolved settings."""
        password = self._resolve_password()

        url = (
            f"{self.driver}://{self.user}:{password}"
            f"@{self.host}:{self.port}/{self.db_name}"
        )

        # Log a masked version — never log real credentials
        masked_url = (
            f"{self.driver}://{self.user}:{_mask(password)}"
            f"@{self.host}:{self.port}/{self.db_name}"
        )
        logger.info("Building DB engine → %s", masked_url)

        return create_engine(
            url,
            pool_pre_ping=True,   # verify connections before use
            pool_recycle=3600,    # recycle connections after 1 h
            echo=False,           # never echo raw SQL with bind params to logs
        )

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    def __enter__(self) -> "DBContext":
        logger.debug("Opening database connection.")
        self._conn = self._engine.connect()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self._conn is None:
            return
        try:
            if exc_type is None:
                self._conn.commit()
                logger.debug("Transaction committed.")
            else:
                self._conn.rollback()
                logger.warning(
                    "Transaction rolled back due to %s: %s",
                    exc_type.__name__ if exc_type else "unknown",
                    exc_val,
                )
        finally:
            self._conn.close()
            self._engine.dispose()
            self._conn = None
            logger.debug("Database connection closed.")

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    def _assert_open(self) -> Connection:
        """Raise if called outside a ``with`` block."""
        if self._conn is None:
            raise RuntimeError(
                "DBContext must be used as a context manager. "
                "Use: 'with DBContext() as db:'"
            )
        return self._conn

    def fetch_one(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Execute *query* and return the first row as a dict, or ``None``.

        Parameters
        ----------
        query:
            SQL query string.  Use ``:name`` placeholders for parameters.
        params:
            Optional dict of bind parameters.

        Returns
        -------
        dict | None
            First row mapped to column names, or ``None`` if no rows.

        Example
        -------
        ::

            row = db.fetch_one("SELECT id, name FROM users WHERE id = :id", {"id": 1})
        """
        conn = self._assert_open()
        start = time.perf_counter()
        try:
            result = conn.execute(text(query), params or {})
            row = result.mappings().fetchone()
            elapsed = time.perf_counter() - start
            logger.info("fetch_one completed in %.3fs — rows returned: %s", elapsed, 1 if row else 0)
            return dict(row) if row else None
        except SQLAlchemyError as exc:
            logger.error("fetch_one failed after %.3fs: %s", time.perf_counter() - start, exc)
            raise

    def fetch_all(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Execute *query* and return all rows as a list of dicts.

        Parameters
        ----------
        query:
            SQL query string.  Use ``:name`` placeholders for parameters.
        params:
            Optional dict of bind parameters.

        Returns
        -------
        list[dict]
            All rows mapped to column names.  Empty list if no rows.

        Example
        -------
        ::

            rows = db.fetch_all(
                "SELECT id, name FROM users WHERE active = :active",
                {"active": True},
            )
        """
        conn = self._assert_open()
        start = time.perf_counter()
        try:
            result = conn.execute(text(query), params or {})
            rows = [dict(r) for r in result.mappings().fetchall()]
            elapsed = time.perf_counter() - start
            logger.info("fetch_all completed in %.3fs — rows returned: %d", elapsed, len(rows))
            return rows
        except SQLAlchemyError as exc:
            logger.error("fetch_all failed after %.3fs: %s", time.perf_counter() - start, exc)
            raise

    def execute_query(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> int:
        """
        Execute a write statement (INSERT / UPDATE / DELETE / DDL).

        Parameters
        ----------
        query:
            SQL statement.  Use ``:name`` placeholders for parameters.
        params:
            Optional dict of bind parameters.

        Returns
        -------
        int
            Number of rows affected (``-1`` if not applicable, e.g. DDL).

        Example
        -------
        ::

            rows_affected = db.execute_query(
                "UPDATE users SET active = :active WHERE id = :id",
                {"active": False, "id": 99},
            )
        """
        conn = self._assert_open()
        start = time.perf_counter()
        try:
            result = conn.execute(text(query), params or {})
            elapsed = time.perf_counter() - start
            row_count: int = result.rowcount if result.rowcount is not None else -1
            logger.info(
                "execute_query completed in %.3fs — rows affected: %d", elapsed, row_count
            )
            return row_count
        except SQLAlchemyError as exc:
            logger.error(
                "execute_query failed after %.3fs: %s", time.perf_counter() - start, exc
            )
            raise
