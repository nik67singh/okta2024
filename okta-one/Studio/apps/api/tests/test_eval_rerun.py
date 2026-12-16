"""Tests for the rerun endpoint and its shared launch path (BTGAI-3313).

Two layers, tested separately:

* **_launch_eval_run** — the core shared by /run-routing and /rerun: lock acquire, EvalJob
  insert (with rerun_of), background task spawn, audit. Exercised directly against a fake
  DB/session, same shape as test_eval_dataset_lock.py, since this is where the actual SQL and
  control flow live.
* **eval_rerun** — the route's OWN logic on top of that shared core: load the source job,
  404 if missing, replay its skill_ids/dataset_id/eval_type, and pass
  eval_id through as rerun_of. _launch_eval_run itself is mocked here so these tests assert
  what eval_rerun passes to it, not the shared core's internals (already covered above).

One thing carries the weight across both: **rerun_of is the only distinguishing input.**
Everything else about how a rerun launches (lock semantics, background task, audit shape) is
identical to a fresh run — BTGAI-3313 chose explicit lineage over an implicit
dataset+agents+eval_type match specifically so two independently-created runs with the same
config stay distinguishable from a real rerun.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

import eval_routes
from middleware.rbac import Principal

ACTOR = "actor@okta.com"


def _principal(email=ACTOR, is_super_admin=False):
    return Principal(user_id=uuid.uuid4(), email=email, is_super_admin=is_super_admin, groups=[])


def _configured():
    return patch.multiple(
        eval_routes,
        LANGGRAPH_EVAL_URL="https://example.com",
        LANGCHAIN_API_KEY="test-key",
        LANGSMITH_ENDPOINT="https://example.com",
    )


# ── _launch_eval_run ─────────────────────────────────────────────────────────────


class _FakeAcquireSession:
    """Stands in for the `async with AsyncSessionLocal() as db:` block — records the
    EvalJob added, and _acquire_dataset_lock's outcome is fixed by the test."""

    def __init__(self, *, lock_acquired=True):
        self.added = []
        self.lock_acquired = lock_acquired
        self.flush = AsyncMock()
        self.commit = AsyncMock()
        self.rollback = AsyncMock()

    def add(self, obj):
        self.added.append(obj)

    async def execute(self, stmt, *_args, **_kwargs):
        # The in-process launcher inserts the job with a Core INSERT; record the row it writes.
        if getattr(stmt, "is_insert", False):
            values = {col.key: bind.value for col, bind in stmt._values.items()}
            self.added.append(SimpleNamespace(**values))
        return MagicMock()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


async def _run_launch(*, session, rerun_of=None, monkeypatch_lock_result=True):
    with patch.object(eval_routes, "AsyncSessionLocal", lambda: session), \
         patch.object(
             eval_routes, "_acquire_dataset_lock", new=AsyncMock(return_value=session.lock_acquired)
         ), \
         patch.object(eval_routes, "asyncio") as asyncio_mock, \
         patch.object(eval_routes, "_fetch_dataset_name", new=AsyncMock(return_value="Some Dataset")), \
         patch.object(eval_routes, "audit"):
        asyncio_mock.create_task = MagicMock(return_value=MagicMock())
        return await eval_routes._launch_eval_run(
            skill_ids=["skill-1"],
            dataset_id="ds-1",
            eval_type="routing_quality",
            okta_one_session="cookie",
            created_by=ACTOR,
            rerun_of=rerun_of,
        )


async def test_launch_sets_rerun_of_on_the_new_job():
    session = _FakeAcquireSession(lock_acquired=True)
    source_eval_id = str(uuid.uuid4())

    new_eval_id = await _run_launch(session=session, rerun_of=source_eval_id)

    assert new_eval_id
    assert len(session.added) == 1
    assert session.added[0].rerun_of == source_eval_id
    session.commit.assert_awaited()


async def test_launch_leaves_rerun_of_null_for_a_fresh_run():
    session = _FakeAcquireSession(lock_acquired=True)

    await _run_launch(session=session, rerun_of=None)

    assert session.added[0].rerun_of is None


async def test_launch_raises_409_and_rolls_back_when_the_dataset_is_locked():
    session = _FakeAcquireSession(lock_acquired=False)

    with pytest.raises(HTTPException) as exc:
        await _run_launch(session=session, rerun_of=str(uuid.uuid4()))

    assert exc.value.status_code == 409
    session.rollback.assert_awaited()
    session.commit.assert_not_called()


async def test_launch_audits_with_the_given_action_and_rerun_of():
    session = _FakeAcquireSession(lock_acquired=True)
    source_eval_id = str(uuid.uuid4())

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: session), \
         patch.object(eval_routes, "_acquire_dataset_lock", new=AsyncMock(return_value=True)), \
         patch.object(eval_routes, "asyncio") as asyncio_mock, \
         patch.object(eval_routes, "_fetch_dataset_name", new=AsyncMock(return_value="DS")), \
         patch.object(eval_routes, "audit") as audit_mock:
        asyncio_mock.create_task = MagicMock(return_value=MagicMock())
        new_eval_id = await eval_routes._launch_eval_run(
            skill_ids=["skill-1"],
            dataset_id="ds-1",
            eval_type="routing_quality",
            okta_one_session="cookie",
            created_by=ACTOR,
            audit_action="eval_job.rerun",
            rerun_of=source_eval_id,
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "eval_job.rerun"
    assert kwargs["target_id"] == new_eval_id
    assert kwargs["rerun_of"] == source_eval_id


# ── eval_rerun ───────────────────────────────────────────────────────────────────


def _request_with_okta_session():
    request = MagicMock()
    request.cookies = {"okta1_session": "cookie-value"}
    return request


async def test_rerun_404s_when_the_source_job_does_not_exist():
    with patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value=None)):
        with pytest.raises(HTTPException) as exc:
            await eval_routes.eval_rerun(
                str(uuid.uuid4()), _request_with_okta_session(), principal=_principal()
            )

    assert exc.value.status_code == 404


async def test_rerun_replays_the_sources_config_and_passes_rerun_of():
    source_eval_id = str(uuid.uuid4())
    source_job = {
        "skill_ids": ["skill-a", "skill-b"],
        "dataset_id": "ds-source",
        "eval_type": "hitl_2turn",
    }
    launch_mock = AsyncMock(return_value=str(uuid.uuid4()))

    with _configured(), \
         patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value=source_job)), \
         patch.object(eval_routes, "_extract_okta_one_session", return_value="cookie"), \
         patch.object(eval_routes, "owns_any", new=AsyncMock(return_value=True)), \
         patch.object(eval_routes, "_launch_eval_run", new=launch_mock):
        result = await eval_routes.eval_rerun(
            source_eval_id, _request_with_okta_session(), principal=_principal()
        )

    launch_mock.assert_called_once()
    _, kwargs = launch_mock.call_args
    assert kwargs["skill_ids"] == ["skill-a", "skill-b"]
    assert kwargs["dataset_id"] == "ds-source"
    assert kwargs["eval_type"] == "hitl_2turn"
    assert kwargs["rerun_of"] == source_eval_id
    assert kwargs["audit_action"] == "eval_job.rerun"
    assert result["rerun_of"] == source_eval_id


async def test_rerun_of_a_full_quality_source_uses_the_route_policy():
    source_job = {"skill_ids": ["skill-a"], "dataset_id": "ds-1", "eval_type": "full_quality"}
    launch_mock = AsyncMock(return_value=str(uuid.uuid4()))

    with _configured(), \
         patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value=source_job)), \
         patch.object(eval_routes, "_extract_okta_one_session", return_value="cookie"), \
         patch.object(eval_routes, "owns_any", new=AsyncMock(return_value=True)), \
         patch.object(eval_routes, "_launch_eval_run", new=launch_mock):
        await eval_routes.eval_rerun(
            str(uuid.uuid4()),
            _request_with_okta_session(),
            principal=_principal(is_super_admin=False),
        )

    launch_mock.assert_awaited_once()


async def test_rerun_of_a_full_quality_source_is_allowed_for_super_admin():
    source_job = {"skill_ids": ["skill-a"], "dataset_id": "ds-1", "eval_type": "full_quality"}
    launch_mock = AsyncMock(return_value=str(uuid.uuid4()))

    with _configured(), \
         patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value=source_job)), \
         patch.object(eval_routes, "_extract_okta_one_session", return_value="cookie"), \
         patch.object(eval_routes, "owns_any", new=AsyncMock(return_value=False)), \
         patch.object(eval_routes, "_launch_eval_run", new=launch_mock):
        await eval_routes.eval_rerun(
            str(uuid.uuid4()),
            _request_with_okta_session(),
            principal=_principal(is_super_admin=True),
        )

    launch_mock.assert_called_once()


@pytest.mark.parametrize(
    "assumed_role, real_ownership, expected_status",
    [
        ("owner", True, None),
        ("owner", False, 403),
        # Strict simulations own nothing, whatever the real user owns.
        ("skill_sme", True, 403),
        ("any_user", True, 403),
    ],
)
async def test_rerun_while_assuming_follows_the_effective_ownership(
    assumed_role, real_ownership, expected_status
):
    source_job = {"skill_ids": ["skill-a"], "dataset_id": "ds-1", "eval_type": "routing_quality"}
    assumed = Principal(
        user_id=uuid.uuid4(),
        email=ACTOR,
        is_super_admin=False,
        groups=[],
        assumed_role=assumed_role,
    )
    launch_mock = AsyncMock(return_value=str(uuid.uuid4()))

    with _configured(), \
         patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value=source_job)), \
         patch.object(eval_routes, "_extract_okta_one_session", return_value="cookie"), \
         patch.object(eval_routes, "owns_any", new=AsyncMock(return_value=real_ownership)), \
         patch.object(eval_routes, "_launch_eval_run", new=launch_mock):
        if expected_status is None:
            await eval_routes.eval_rerun(
                str(uuid.uuid4()), _request_with_okta_session(), principal=assumed
            )
            launch_mock.assert_called_once()
        else:
            with pytest.raises(HTTPException) as exc:
                await eval_routes.eval_rerun(
                    str(uuid.uuid4()), _request_with_okta_session(), principal=assumed
                )
            assert exc.value.status_code == expected_status
            launch_mock.assert_not_called()


async def test_rerun_requires_an_okta_one_session():
    source_job = {"skill_ids": ["skill-a"], "dataset_id": "ds-1", "eval_type": "routing_quality"}

    with _configured(), \
         patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value=source_job)), \
         patch.object(eval_routes, "_extract_okta_one_session", return_value=None), \
         patch.object(eval_routes, "owns_any", new=AsyncMock(return_value=True)):
        with pytest.raises(HTTPException) as exc:
            await eval_routes.eval_rerun(
                str(uuid.uuid4()), _request_with_okta_session(), principal=_principal()
            )

    assert exc.value.status_code == 428


async def test_rerun_denies_a_caller_who_does_not_own_any_named_parent_skill():
    source_job = {"skill_ids": ["skill-a"], "dataset_id": "ds-1", "eval_type": "routing_quality"}

    with _configured(), \
         patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value=source_job)), \
         patch.object(eval_routes, "owns_any", new=AsyncMock(return_value=False)):
        with pytest.raises(HTTPException) as exc:
            await eval_routes.eval_rerun(
                str(uuid.uuid4()),
                _request_with_okta_session(),
                principal=_principal(is_super_admin=False),
            )

    assert exc.value.status_code == 403


async def test_rerun_denies_a_caller_when_the_source_eval_names_no_parent_skill():
    source_job = {"skill_ids": [], "dataset_id": "ds-1", "eval_type": "routing_quality"}

    with _configured(), \
         patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value=source_job)):
        with pytest.raises(HTTPException) as exc:
            await eval_routes.eval_rerun(
                str(uuid.uuid4()),
                _request_with_okta_session(),
                principal=_principal(is_super_admin=False),
            )

    assert exc.value.status_code == 403
