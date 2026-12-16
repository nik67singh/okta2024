"""Async PostgreSQL repository for persisting user feedback on agent messages."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from observability import get_logger

logger = get_logger(__name__)


class FeedbackRepository:
    """Read/write feedback records against the middleware DB.

    One instance per FastAPI app (attached to ``app.state.feedback_repo``).
    The pool is opened at app startup and closed on shutdown.
    """

    def __init__(self, database_uri: str) -> None:
        self._pool = AsyncConnectionPool(
            database_uri, min_size=1, max_size=5, open=False
        )

    async def open(self) -> None:
        """Open the connection pool. Called once at app startup."""
        await self._pool.open()
        logger.info("Middleware DB connection pool opened (feedback)")

    async def close(self) -> None:
        """Close the connection pool. Called once at app shutdown."""
        await self._pool.close()
        logger.info("Middleware DB connection pool closed (feedback)")

    async def insert(
        self,
        *,
        thread_id: str,
        message_id: str,
        user_id: str,
        user_email: Optional[str],
        helpful: bool,
        reasons: list[str],
        comment: Optional[str],
        question: str,
        answer: str,
        agent_name: str,
        skills_used: list[str],
        source_docs: list[str],
        run_id: Optional[str] = None,
        channel: str = "web",
    ) -> None:
        """Append a new feedback record.

        Feedback is append-only: each call inserts a new row, so re-submitting
        feedback on the same (thread_id, message_id) preserves the prior rows
        rather than overwriting them.
        """
        async with self._pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO feedback (
                    thread_id, message_id, user_id, user_email,
                    helpful, reasons, comment, question, answer,
                    agent_name, skills_used, source_docs, run_id, channel,
                    created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
                """,
                (
                    thread_id,
                    message_id,
                    user_id,
                    user_email,
                    helpful,
                    reasons,
                    comment,
                    question,
                    answer,
                    agent_name,
                    skills_used,
                    source_docs,
                    run_id,
                    channel,
                ),
            )

    async def list_feedback(
        self,
        *,
        start: datetime,
        end: datetime,
        skill_names: Optional[list[str]],
        limit: int,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Return feedback rows in ``[start, end)`` newest first.

        ``skill_names=None`` returns rows for every skill (the caller has already decided
        this is allowed, e.g. a super admin); an empty list is a real filter that matches
        nothing, so it is passed through as-is rather than treated the same as ``None``.
        """
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                if skill_names is None:
                    await cur.execute(
                        "SELECT * FROM feedback WHERE created_at >= %s AND created_at < %s "
                        "ORDER BY created_at DESC LIMIT %s OFFSET %s",
                        (start, end, limit, offset),
                    )
                else:
                    await cur.execute(
                        "SELECT * FROM feedback WHERE created_at >= %s AND created_at < %s "
                        "AND skills_used && %s "
                        "ORDER BY created_at DESC LIMIT %s OFFSET %s",
                        (start, end, skill_names, limit, offset),
                    )
                return await cur.fetchall()

    async def get_by_thread(self, thread_id: str) -> dict[str, dict[str, Any]]:
        """Return the latest feedback keyed by message_id for a thread.

        Used by the history endpoint to embed feedback state into each message
        in a single indexed DB query rather than one lookup per message. Since
        feedback is append-only, a message may have several rows; ``DISTINCT ON``
        returns only the most recent submission per message.
        """
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    "SELECT DISTINCT ON (message_id) "
                    "message_id, helpful, reasons, comment "
                    "FROM feedback WHERE thread_id = %s "
                    "ORDER BY message_id, created_at DESC",
                    (thread_id,),
                )
                rows = await cur.fetchall()
        return {row["message_id"]: row for row in rows}
