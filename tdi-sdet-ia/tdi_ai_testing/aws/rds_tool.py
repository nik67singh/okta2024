"""
RDS Tool — High-level abstract helper methods for common AWS RDS operations.

Wraps ``DBContext`` to provide a simple, reusable interface for querying,
creating, and updating records without needing to write raw SQL in tests.

All connection settings and credentials are resolved automatically from AWS
Secrets Manager via ``DB_SECRET_NAME`` — no manual env var exports required.

Usage::

    from tdi_ai_testing.aws.rds_tool import RDSTool as Tool

    # Query records
    rows = Tool.QueryFromRDS(
        "public.users",
        "SELECT * FROM public.users WHERE status = :status",
        {"status": "active"},
    )

    # Create a new record
    success = Tool.CreateNewRecordToRDS(
        "public.users",
        {
            "email":    "newuser@example.com",
            "status":   "active",
            "metadata": {"role": "user", "age": 30},
        },
    )

    # Update an existing record
    result = Tool.UpdateRecordInRDS(
        "public.users",
        record_id=1,
        updates={"status": "inactive", "email": "updated@example.com"},
    )
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

from tdi_ai_testing.aws.db_helper import DBContext

logger = logging.getLogger(__name__)


class RDSTool:
    """
    Abstract helper for common RDS table operations.

    All methods are static — no instantiation needed.  Each call opens a
    fresh ``DBContext`` connection, executes the operation, and closes it.

    Import alias::

        from tdi_ai_testing.aws.rds_tool import RDSTool as Tool
    """

    @staticmethod
    def QueryFromRDS(
        table_name: str,
        query: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Execute a SELECT query against the RDS instance.

        Parameters
        ----------
        table_name:
            Table name used for logging context (e.g. ``"public.users"``).
        query:
            Full SQL query string.  Use ``:name`` placeholders for parameters.
        params:
            Optional dict of bind parameters.

        Returns
        -------
        list[dict]
            All matching rows as a list of dicts.  Empty list if no rows.

        Example
        -------
        ::

            rows = Tool.QueryFromRDS(
                "public.users",
                "SELECT * FROM public.users WHERE status = :status",
                {"status": "active"},
            )
        """
        logger.info("QueryFromRDS → table: %s", table_name)
        with DBContext() as db:
            return db.fetch_all(query, params)

    @staticmethod
    def CreateNewRecordToRDS(
        table_name: str,
        record: Dict[str, Any],
    ) -> bool:
        """
        Insert a new record into *table_name*.

        Builds a parameterized ``INSERT`` statement from the *record* dict keys.

        Parameters
        ----------
        table_name:
            Fully-qualified table name (e.g. ``"public.users"``).
        record:
            Dict of column → value pairs for the new row.

        Returns
        -------
        bool
            ``True`` if the row was inserted successfully, ``False`` otherwise.

        Raises
        ------
        ValueError
            If *record* is empty.

        Example
        -------
        ::

            success = Tool.CreateNewRecordToRDS(
                "public.users",
                {
                    "email":    "newuser@example.com",
                    "status":   "active",
                    "metadata": {"role": "user", "age": 30},
                },
            )
        """
        if os.getenv("EVAL_WRITE_DB", "false").lower() != "true":
            logger.debug("EVAL_WRITE_DB not set — skipping DB write for table: %s", table_name)
            return False

        if not record:
            raise ValueError("record dict must not be empty.")

        columns = ", ".join(record.keys())
        placeholders = ", ".join(f":{k}" for k in record.keys())
        query = f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})"

        logger.info(
            "CreateNewRecordToRDS → table: %s  columns: %s", table_name, columns
        )
        with DBContext() as db:
            rows_affected = db.execute_query(query, record)
        return rows_affected > 0

    @staticmethod
    def UpdateRecordInRDS(
        table_name: str,
        record_id: Any,
        updates: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Update an existing record in *table_name* identified by its ``id``.

        Builds a parameterized ``UPDATE`` statement from the *updates* dict keys.

        Parameters
        ----------
        table_name:
            Fully-qualified table name (e.g. ``"public.users"``).
        record_id:
            Value of the ``id`` primary-key column for the row to update.
        updates:
            Dict of column → new value pairs.

        Returns
        -------
        dict
            ``{"success": bool, "rows_affected": int}``

        Raises
        ------
        ValueError
            If *updates* is empty.

        Example
        -------
        ::

            result = Tool.UpdateRecordInRDS(
                "public.users",
                record_id=1,
                updates={"status": "inactive", "email": "updated@example.com"},
            )
        """
        if not updates:
            raise ValueError("updates dict must not be empty.")

        set_clause = ", ".join(f"{col} = :{col}" for col in updates.keys())
        query = f"UPDATE {table_name} SET {set_clause} WHERE id = :_record_id"
        params = {**updates, "_record_id": record_id}

        logger.info(
            "UpdateRecordInRDS → table: %s  id: %s  fields: %s",
            table_name,
            record_id,
            list(updates.keys()),
        )
        with DBContext() as db:
            rows_affected = db.execute_query(query, params)
        return {"success": rows_affected > 0, "rows_affected": rows_affected}
