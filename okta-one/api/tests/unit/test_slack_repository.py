"""SlackRepository identity lookup — link TTL."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.slack_repository import SlackRepository

TTL = 604800


def _repo_returning(row: tuple[str] | None) -> tuple[SlackRepository, AsyncMock]:
    repo = SlackRepository("postgresql://unused", link_ttl_seconds=TTL)
    cur = AsyncMock()
    cur.fetchone.return_value = row
    conn = MagicMock()
    conn.cursor.return_value.__aenter__.return_value = cur
    repo._pool = MagicMock()
    repo._pool.connection.return_value.__aenter__.return_value = conn
    return repo, cur


@pytest.mark.asyncio
async def test_get_user_sub_filters_on_link_ttl() -> None:
    repo, cur = _repo_returning(("sub-123",))

    assert await repo.get_user_sub(enterprise_id="E1", slack_user_id="U1") == "sub-123"

    sql, params = cur.execute.await_args.args
    assert "linked_at > NOW() - make_interval(secs => %s)" in sql
    assert params == ("E1", "U1", TTL)


@pytest.mark.asyncio
async def test_get_user_sub_expired_binding_reads_as_unlinked() -> None:
    repo, _ = _repo_returning(None)

    assert await repo.get_user_sub(enterprise_id="E1", slack_user_id="U1") is None
