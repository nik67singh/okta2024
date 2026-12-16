"""
Live integration test — RDSTool helper methods against real RDS.

Demonstrates all three helper methods end-to-end:
  - Tool.QueryFromRDS
  - Tool.CreateNewRecordToRDS
  - Tool.UpdateRecordInRDS

Prerequisites
-------------
Set ``DB_SECRET_NAME`` in ``config/.env``::

    DB_SECRET_NAME=Test_Database_Credentials_Template

Ensure your AWS SSO session is active::

    aws sso login --profile okta-bt-ia-devprod-cicd

Run::

    pytest tdi_ai_testing/tools/test_rds_tool_live.py -v -s
"""

import json
import logging
import os

import pytest

from tdi_ai_testing.aws.rds_tool import RDSTool as Tool

logger = logging.getLogger(__name__)

_TEST_EMAIL = "testuser_rdstool@example.com"


def _has_db_credentials() -> bool:
    return bool(os.getenv("DB_SECRET_NAME") or os.getenv("DB_PASSWORD"))


pytestmark = pytest.mark.skipif(
    not _has_db_credentials(),
    reason="DB credentials not configured. Set DB_SECRET_NAME in config/.env to run.",
)


def test_query_from_rds():
    """Tool.QueryFromRDS returns rows from public.users."""
    rows = Tool.QueryFromRDS(
        "public.users",
        "SELECT id, email, status FROM public.users LIMIT 3",
    )
    logger.info("QueryFromRDS returned %d row(s): %s", len(rows), rows)
    assert isinstance(rows, list)
    assert len(rows) > 0
    assert "id" in rows[0]
    assert "email" in rows[0]


def test_create_new_record_to_rds():
    """Tool.CreateNewRecordToRDS inserts a new row into public.users."""
    # Clean up any leftover row from a previous run using execute_query directly
    from tdi_ai_testing.aws.db_helper import DBContext
    with DBContext() as db:
        db.execute_query(
            "DELETE FROM public.users WHERE email = :email",
            {"email": _TEST_EMAIL},
        )

    success = Tool.CreateNewRecordToRDS(
        "public.users",
        {
            "email":    _TEST_EMAIL,
            "status":   "active",
            "metadata": json.dumps({"role": "tester", "age": 99}),
        },
    )
    logger.info("CreateNewRecordToRDS success: %s", success)
    assert success is True

    # Verify the row is actually in the DB
    rows = Tool.QueryFromRDS(
        "public.users",
        "SELECT id, email, status FROM public.users WHERE email = :email",
        {"email": _TEST_EMAIL},
    )
    assert len(rows) == 1
    assert rows[0]["email"] == _TEST_EMAIL
    assert rows[0]["status"] == "active"


def test_update_record_in_rds():
    """Tool.UpdateRecordInRDS updates an existing row in public.users."""
    # Ensure the test row exists
    rows = Tool.QueryFromRDS(
        "public.users",
        "SELECT id FROM public.users WHERE email = :email",
        {"email": _TEST_EMAIL},
    )
    assert rows, f"Test row not found — run test_create_new_record_to_rds first."

    record_id = rows[0]["id"]
    result = Tool.UpdateRecordInRDS(
        "public.users",
        record_id=record_id,
        updates={"status": "inactive"},
    )
    logger.info("UpdateRecordInRDS result: %s", result)
    assert result["success"] is True
    assert result["rows_affected"] == 1

    # Verify the update persisted
    updated = Tool.QueryFromRDS(
        "public.users",
        "SELECT status FROM public.users WHERE id = :id",
        {"id": record_id},
    )
    assert updated[0]["status"] == "inactive"
