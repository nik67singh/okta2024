"""
Sample validation test — AWS RDS connectivity via DBContext.

Verifies that the framework can connect to the configured RDS instance and
execute a basic ``SELECT 1`` query.

Prerequisites
-------------
Set ``DB_SECRET_NAME`` in ``config/.env`` — all connection details (host,
port, username, password) are resolved automatically from AWS Secrets Manager::

    DB_SECRET_NAME=Test_Database_Credentials_Template

Ensure your AWS SSO session is active::

    aws sso login --profile okta-bt-ia-devprod-cicd

Run::

    pytest tdi_ai_testing/tools/test_db_connection.py -v -s
"""

import logging
import os

import pytest

from tdi_ai_testing.aws.db_helper import DBContext

logger = logging.getLogger(__name__)


def _has_db_credentials() -> bool:
    """Return True if at least one password source is configured."""
    return bool(os.getenv("DB_PASSWORD") or os.getenv("DB_SECRET_NAME"))


@pytest.mark.skipif(
    not _has_db_credentials(),
    reason=(
        "DB credentials not configured. "
        "Set DB_PASSWORD (local) or DB_SECRET_NAME (AWS) to run this test."
    ),
)
def test_select_one_returns_result():
    """
    Connect to the configured RDS instance and execute ``SELECT 1``.

    Passes when a row is returned and the value equals 1, proving:
    - Credentials resolve correctly (env var or Secrets Manager)
    - SQLAlchemy can open and close the connection
    - Parameterized query execution works end-to-end
    """
    logger.info(
        "DB connectivity check — host=%s  port=%s  db=%s  user=%s  secret=%s",
        os.getenv("DB_HOST", "(default)"),
        os.getenv("DB_PORT", "5432"),
        os.getenv("DB_NAME", "(default)"),
        os.getenv("DB_USER", "(default)"),
        os.getenv("DB_SECRET_NAME", "(not set — using DB_PASSWORD)"),
    )

    with DBContext() as db:
        row = db.fetch_one("SELECT 1 AS ping")

    assert row is not None, "Expected a row from SELECT 1, got None"
    assert list(row.values())[0] == 1, f"Expected value 1, got {list(row.values())[0]}"
    logger.info("✅ SELECT 1 returned: %s", row)
