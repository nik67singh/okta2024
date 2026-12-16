"""Slack identity and thread-mapping persistence.

Data classification: Okta Restricted — rows bind a Slack account to an Okta
identity, which is the authorization fact the agent acts on.

Shares the middleware DB pool pattern with FeedbackRepository. Both tables are
keyed on ``enterprise_id`` (not ``team_id``) — a Grid user has one global id
while ``team_id`` varies per session.
"""

from __future__ import annotations

from typing import Any

from observability import get_logger
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

logger = get_logger(__name__)


class SlackRepository:
    """Read/write Slack identity + thread mappings against the middleware DB."""

    def __init__(self, database_uri: str, *, link_ttl_seconds: int) -> None:
        self._pool = AsyncConnectionPool(database_uri, min_size=1, max_size=5, open=False)
        self._link_ttl_seconds = link_ttl_seconds

    async def open(self) -> None:
        await self._pool.open()
        logger.info("Middleware DB connection pool opened (slack)")

    async def close(self) -> None:
        await self._pool.close()
        logger.info("Middleware DB connection pool closed (slack)")

    # ── Identity ──────────────────────────────────────────────────────────

    async def get_user_sub(self, *, enterprise_id: str, slack_user_id: str) -> str | None:
        """Resolve a Slack user to their Okta ``user_sub``, or None if unlinked.

        A binding older than the link TTL reads as unlinked, so the user is sent
        through the normal connect prompt. The row is left in place: re-linking
        upserts it and resets ``linked_at``.
        """
        async with self._pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                "SELECT user_sub FROM slack_identity "
                "WHERE enterprise_id = %s AND slack_user_id = %s "
                "AND linked_at > NOW() - make_interval(secs => %s)",
                (enterprise_id, slack_user_id, self._link_ttl_seconds),
            )
            row = await cur.fetchone()
        return str(row[0]) if row else None

    async def link_identity(
        self,
        *,
        enterprise_id: str,
        slack_user_id: str,
        user_sub: str,
    ) -> None:
        """Bind a Slack user to an Okta identity.

        Re-linking overwrites ``user_sub`` and resets ``linked_at`` — the row
        should reflect the binding currently in force. Re-pointing is allowed
        rather than rejected: a recycled Slack account legitimately needs it, and
        failing closed would leave the user stuck with no self-service recovery.

        Old thread mappings are deliberately left in place. They become
        unreachable anyway, since every lookup is scoped to the caller's
        ``user_sub``.
        """
        async with self._pool.connection() as conn, conn.cursor() as cur:
            # Read the incumbent first: Postgres exposes no OLD row to an upsert's
            # RETURNING, and this only feeds a log line, so a race is harmless.
            await cur.execute(
                "SELECT user_sub FROM slack_identity "
                "WHERE enterprise_id = %s AND slack_user_id = %s",
                (enterprise_id, slack_user_id),
            )
            row = await cur.fetchone()
            previous = str(row[0]) if row and row[0] else ""

            await cur.execute(
                """
                INSERT INTO slack_identity (enterprise_id, slack_user_id, user_sub, linked_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (enterprise_id, slack_user_id)
                DO UPDATE SET user_sub = EXCLUDED.user_sub, linked_at = NOW()
                """,
                (enterprise_id, slack_user_id, user_sub),
            )

        if previous and previous != user_sub:
            # Security-relevant: a Slack account changing hands. Expected for a
            # recycled account, otherwise worth investigating.
            logger.warning(
                "Slack identity re-pointed to a different Okta user",
                slack_user=slack_user_id[:12],
                previous_user_sub=previous[:8],
                new_user_sub=user_sub[:8],
            )
        logger.info(
            "Slack identity linked",
            slack_user=slack_user_id[:12],
            user_sub=user_sub[:8],
        )

    async def unlink_identity(self, *, enterprise_id: str, slack_user_id: str) -> bool:
        """Hard-delete a binding. Returns True if a row was removed."""
        async with self._pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                "DELETE FROM slack_identity WHERE enterprise_id = %s AND slack_user_id = %s",
                (enterprise_id, slack_user_id),
            )
            deleted = cur.rowcount > 0
        if deleted:
            logger.info("Slack identity unlinked", slack_user=slack_user_id[:12])
        return deleted

    # ── Thread mapping ────────────────────────────────────────────────────

    async def get_lgp_thread_id(
        self,
        *,
        enterprise_id: str,
        slack_channel_id: str,
        slack_thread_ts: str,
        user_sub: str,
    ) -> str | None:
        """Slack → Dex for this caller. None means they have no thread here yet.

        Filtered on user_sub, so a lookup can only ever return the caller's own
        mapping — another user's row in the same Slack thread is invisible rather
        than merely rejected downstream.
        """
        async with self._pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                "SELECT lgp_thread_id FROM slack_thread_map "
                "WHERE enterprise_id = %s AND slack_channel_id = %s "
                "AND slack_thread_ts = %s AND user_sub = %s",
                (enterprise_id, slack_channel_id, slack_thread_ts, user_sub),
            )
            row = await cur.fetchone()
        return str(row[0]) if row else None

    async def get_slack_location(self, *, lgp_thread_id: str) -> dict[str, Any] | None:
        """Dex → Slack. Where to post for a given LangGraph thread (HITL cards).

        Returns ``user_sub`` too, so a caller knows who the card is for and not
        only where it goes — in a channel thread several users each have their own
        mapping. Single-row by construction: ``lgp_thread_id`` is UNIQUE.
        """
        async with (
            self._pool.connection() as conn,
            conn.cursor(row_factory=dict_row) as cur,
        ):
            await cur.execute(
                "SELECT enterprise_id, slack_channel_id, slack_thread_ts, "
                "slack_user_id, user_sub, channel_type FROM slack_thread_map "
                "WHERE lgp_thread_id = %s",
                (lgp_thread_id,),
            )
            row = await cur.fetchone()
        return dict(row) if row else None

    async def map_thread(
        self,
        *,
        enterprise_id: str,
        slack_channel_id: str,
        slack_thread_ts: str,
        slack_user_id: str,
        lgp_thread_id: str,
        user_sub: str,
        channel_type: str = "",
    ) -> str:
        """Record a Slack↔LangGraph thread pair, returning the effective mapping.

        ``DO NOTHING`` + re-read rather than ``DO UPDATE``: if two concurrent
        messages on a new thread both create a LangGraph thread, the first write
        wins and the loser gets the winner's id back, so both continue the same
        conversation instead of silently forking it.

        The conflict target includes user_sub, so a second participant in the same
        Slack thread inserts their own row rather than colliding with the first.
        """
        async with self._pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO slack_thread_map (
                    enterprise_id, slack_channel_id, slack_thread_ts,
                    slack_user_id, lgp_thread_id, user_sub, channel_type, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (enterprise_id, slack_channel_id, slack_thread_ts, user_sub)
                DO NOTHING
                RETURNING lgp_thread_id
                """,
                (
                    enterprise_id,
                    slack_channel_id,
                    slack_thread_ts,
                    slack_user_id,
                    lgp_thread_id,
                    user_sub,
                    channel_type,
                ),
            )
            row = await cur.fetchone()
            if row is not None:
                return str(row[0])

            await cur.execute(
                "SELECT lgp_thread_id FROM slack_thread_map "
                "WHERE enterprise_id = %s AND slack_channel_id = %s "
                "AND slack_thread_ts = %s AND user_sub = %s",
                (enterprise_id, slack_channel_id, slack_thread_ts, user_sub),
            )
            existing = await cur.fetchone()

        if existing is None:
            # Lost the race, then the winner's row vanished. Should not happen.
            raise RuntimeError("slack_thread_map insert conflicted but no row found")

        won = str(existing[0])
        if won != lgp_thread_id:
            logger.info(
                "Concurrent Slack thread creation — reusing existing mapping",
                discarded=lgp_thread_id,
                kept=won,
            )
        return won

    async def repoint_thread(
        self,
        *,
        enterprise_id: str,
        slack_channel_id: str,
        slack_thread_ts: str,
        slack_user_id: str,
        lgp_thread_id: str,
        user_sub: str,
        channel_type: str = "",
    ) -> None:
        """Force this caller's mapping to ``lgp_thread_id``, replacing any existing row.

        Separate from ``map_thread`` because the semantics are opposite: that one
        must NOT clobber a concurrent writer, this one exists precisely to replace
        a row that failed the ownership check. Without it the rejected mapping
        would survive and the caller would stay locked out of the conversation.
        """
        async with self._pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO slack_thread_map (
                    enterprise_id, slack_channel_id, slack_thread_ts,
                    slack_user_id, lgp_thread_id, user_sub, channel_type, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (enterprise_id, slack_channel_id, slack_thread_ts, user_sub)
                DO UPDATE SET
                    lgp_thread_id = EXCLUDED.lgp_thread_id,
                    slack_user_id = EXCLUDED.slack_user_id,
                    channel_type  = EXCLUDED.channel_type,
                    created_at    = NOW()
                """,
                (
                    enterprise_id,
                    slack_channel_id,
                    slack_thread_ts,
                    slack_user_id,
                    lgp_thread_id,
                    user_sub,
                    channel_type,
                ),
            )
        logger.warning(
            "Slack thread mapping repointed",
            lgp_thread_id=lgp_thread_id,
            user_sub=user_sub[:8],
        )
