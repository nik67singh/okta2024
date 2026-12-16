"""Category pinning keeps draft skills out and validates skill/category pairs."""

from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agent_core.core.database import DatabaseManager
from agent_core.core.errors import ErrorCode
from agent_core.graph.nodes.intent_check import IntentCheckNode, PinnedScopeError


def _node(skills_by_id=None, skills_by_category=None):
    registry = MagicMock()
    registry.get_skills_by_ids = AsyncMock(return_value=skills_by_id or [])
    registry.get_active_skills_by_category_ids = AsyncMock(
        return_value=skills_by_category or []
    )
    router = MagicMock()
    router.route = AsyncMock(return_value=[])
    router._config = MagicMock(
        FAST_PATH_CONFIDENCE=0.82,
        FAST_PATH_GAP=0.15,
        TOPIC_FAST_PATH_CONFIDENCE=0.62,
    )
    return IntentCheckNode(registry, router), registry, router


async def _run(node, **pins):
    with (
        patch("agent_core.graph.nodes.intent_check.ensure_request_context"),
        patch("agent_core.graph.nodes.intent_check.emit_metric"),
        patch("agent_core.graph.nodes.intent_check.push_thinking_step"),
    ):
        return await node({"question": "help", **pins})


@pytest.mark.asyncio
async def test_category_only_routes_active_category_skills():
    active = {"skill_id": "active-1", "skill_name": "Revenue", "category_name": "RevAI"}
    node, registry, router = _node(skills_by_category=[active])

    await _run(node, _pinned_category_ids=["revai-id"])

    registry.get_active_skills_by_category_ids.assert_awaited_once_with(["revai-id"])
    registry.get_skills_by_ids.assert_not_awaited()
    assert router.route.call_args.kwargs["candidate_skill_ids"] == ["active-1"]


@pytest.mark.asyncio
async def test_category_without_active_skills_raises_actionable_error():
    node, _, router = _node()

    with pytest.raises(
        PinnedScopeError, match="Pinned category has no active skills available"
    ) as exc_info:
        await _run(node, _pinned_category_ids=["draft-only-category"])

    assert exc_info.value.error_code == ErrorCode.PINNED_SCOPE_INVALID
    router.route.assert_not_awaited()


@pytest.mark.asyncio
async def test_matching_skill_and_category_routes_only_that_skill():
    pinned = {
        "skill_id": "draft-1",
        "skill_name": "Revenue draft",
        "category_id": "revai-id",
        "category_name": "RevAI",
    }
    node, registry, router = _node(skills_by_id=[pinned])

    await _run(node, _pinned_skill_ids=["draft-1"], _pinned_category_ids=["revai-id"])

    registry.get_active_skills_by_category_ids.assert_not_awaited()
    assert router.route.call_args.kwargs["candidate_skill_ids"] == ["draft-1"]


@pytest.mark.asyncio
async def test_multiple_matching_skill_category_pairs():
    skills = [
        {
            "skill_id": "revai-1",
            "skill_name": "Revenue",
            "category_id": "revai-id",
            "category_name": "RevAI",
        },
        {
            "skill_id": "pops-1",
            "skill_name": "People",
            "category_id": "pops-id",
            "category_name": "POPS",
        },
    ]
    node, _, router = _node(skills_by_id=skills)

    await _run(
        node,
        _pinned_skill_ids=["revai-1", "pops-1"],
        _pinned_category_ids=["revai-id", "pops-id"],
    )

    assert router.route.call_args.kwargs["candidate_skill_ids"] == ["revai-1", "pops-1"]


@pytest.mark.asyncio
@pytest.mark.parametrize("category_ids", [["pops-id"], ["revai-id", "pops-id"]])
async def test_mismatched_skill_and_category_raise_clear_error(category_ids):
    pinned = {
        "skill_id": "draft-1",
        "skill_name": "Revenue draft",
        "category_id": "revai-id",
        "category_name": "RevAI",
    }
    node, _, router = _node(skills_by_id=[pinned])

    with pytest.raises(
        PinnedScopeError, match="Pinned skill IDs and category IDs do not match"
    ) as exc_info:
        await _run(
            node, _pinned_skill_ids=["draft-1"], _pinned_category_ids=category_ids
        )

    assert exc_info.value.error_code == ErrorCode.PINNED_SCOPE_INVALID
    router.route.assert_not_awaited()


def test_category_lookup_uses_active_view_and_live_category():
    db = DatabaseManager.__new__(DatabaseManager)
    cursor = MagicMock()
    cursor.fetchall.return_value = []
    cursor.__enter__.return_value = cursor
    connection = MagicMock()
    connection.cursor.return_value = cursor

    @contextmanager
    def connection_context():
        yield connection

    db.get_connection = connection_context
    db.get_active_skills_by_category_ids(["revai-id"])
    sql, params = cursor.execute.call_args.args
    assert "FROM v_skill_router v" in sql
    assert "sc.deleted_at IS NULL" in sql
    assert params == (["revai-id"],)
