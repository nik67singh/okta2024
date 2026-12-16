"""BTGAI-3776: a Deactivated Expert Agent is never evaluated.

The check lives in _run_eval_background's skill resolution rather than at submit time, so it
also catches a rerun of an experiment whose agent was deactivated after the original run. The
job must fail with a reason naming the agent, before any BFF call is made.
"""

import asyncio
import uuid
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import eval_routes

SKILL_ID = str(uuid.uuid4())


def _run(status: str):
    skill = MagicMock()
    skill.skill_id = SKILL_ID
    skill.skill_name = "legal-escalation"
    skill.status = status

    result = MagicMock()
    result.scalar_one_or_none.return_value = skill
    db = AsyncMock()
    db.execute = AsyncMock(return_value=result)

    @asynccontextmanager
    async def _session():
        yield db

    updates = []

    async def _update(_eval_id, **kwargs):
        updates.append(kwargs)

    client = MagicMock(side_effect=AssertionError("no BFF call expected"))
    with (
        patch.object(eval_routes, "AsyncSessionLocal", _session),
        patch.object(eval_routes, "_update_eval_job", _update),
        patch.object(eval_routes, "_get_eval_job", AsyncMock(return_value={"status": "running"})),
        patch.object(eval_routes.httpx, "AsyncClient", client),
    ):
        asyncio.run(
            eval_routes._run_eval_background(
                eval_id=str(uuid.uuid4()),
                skill_ids=[SKILL_ID],
                dataset_id="dataset",
                okta_one_session="session",
            )
        )
    return updates, client


@pytest.mark.parametrize("status", ["deactivated", " Deactivated "])
def test_a_deactivated_agent_fails_the_job_before_any_bff_call(status):
    updates, client = _run(status)

    assert updates[0]["status"] == "error"
    assert "legal-escalation" in updates[0]["error"]
    assert "deactivated" in updates[0]["error"]
    client.assert_not_called()
