from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import DBAPIError

from schemas import (
    AddSkillToolRequest,
    BulkDeleteUtterancesRequest,
    CloneSkillRequest,
    EditUtteranceRequest,
    UpdateSkillRequest,
)
from skills import routes
from tests.sqlcapture import render


SKILL_ID = "00000000-0000-4000-8000-000000000101"
UTTERANCE_ID = "00000000-0000-4000-8000-000000000102"
TOOL_ID = "00000000-0000-4000-8000-000000000103"


def skill(status: str):
    return SimpleNamespace(
        skill_id=SKILL_ID,
        skill_name="IT support",
        skill_description="Help employees",
        status=status,
        collection_id=None,
        collection_source=None,
        guardrail_config=None,
        escalation_rule=None,
        min_confidence=None,
        system_prompt_name=None,
        updated_at=None,
        last_updated_by=None,
    )


class SkillLockResult:
    def __init__(self, row):
        self.row = row

    def scalar_one_or_none(self):
        return self.row

    def scalars(self):
        return SimpleNamespace(all=lambda: [])


@pytest.mark.parametrize("status", ["staging", "pending", "active", "failed"])
async def test_update_rejects_non_editable_lifecycle_statuses(status):
    db = AsyncMock()
    row = skill(status)

    with patch.object(
        routes,
        "_locking_rows_for_utterance_mutations",
        new=AsyncMock(return_value=(row, [])),
    ):
        with pytest.raises(HTTPException) as exc:
            await routes.update_skill(
                SKILL_ID,
                UpdateSkillRequest(skill_description="Changed"),
                db=db,
                authorization=None,
                principal=None,
            )

    assert exc.value.status_code == 409
    assert exc.value.detail == {
        "code": "SKILL_NOT_EDITABLE",
        "message": (
            f"Coworker Skill in {status} status cannot be edited. "
            "Clone it to create an editable draft."
        ),
    }
    db.commit.assert_not_awaited()
    db.rollback.assert_awaited_once()
    assert row.skill_description == "Help employees"


async def test_update_allows_an_authorized_draft():
    db = AsyncMock()
    row = skill("draft")

    with (
        patch.object(
            routes,
            "_locking_rows_for_utterance_mutations",
            new=AsyncMock(return_value=(row, [])),
        ),
        patch.object(
            routes,
            "get_skill_by_id",
            new=AsyncMock(return_value="saved"),
        ),
    ):
        result = await routes.update_skill(
            SKILL_ID,
            UpdateSkillRequest(),
            db=db,
            authorization=None,
            principal=None,
        )

    assert result == "saved"
    db.commit.assert_awaited_once()
    db.rollback.assert_not_awaited()


async def test_super_admin_cannot_bypass_the_lifecycle_guard():
    db = AsyncMock()
    principal = SimpleNamespace(is_super_admin=True, email="admin@example.com")

    with patch.object(
        routes,
        "_locking_rows_for_utterance_mutations",
        new=AsyncMock(return_value=(skill("active"), [])),
    ):
        with pytest.raises(HTTPException) as exc:
            await routes.update_skill(
                SKILL_ID,
                UpdateSkillRequest(skill_description="Changed"),
                db=db,
                authorization=None,
                principal=principal,
            )

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_NOT_EDITABLE"


@pytest.mark.parametrize("status", ["draft", "archived", "disabled"])
def test_lifecycle_guard_allows_statuses_outside_the_restricted_set(status):
    routes._assert_skill_editable(skill(status))


@pytest.mark.parametrize(
    "mutation",
    ["edit_utterance", "bulk_delete", "delete_utterance", "add_tool", "remove_tool"],
)
async def test_guarded_mutation_routes_reject_active_agents(mutation):
    db = AsyncMock()
    statements = []

    async def execute(statement, *_args, **_kwargs):
        statements.append(render(statement)[0])
        return SkillLockResult(skill("active"))

    db.execute.side_effect = execute

    with pytest.raises(HTTPException) as exc:
        if mutation == "edit_utterance":
            await routes.edit_skill_utterance(
                SKILL_ID,
                UTTERANCE_ID,
                EditUtteranceRequest(utterance_text="Updated text"),
                db=db,
                authorization=None,
                principal=None,
            )
        elif mutation == "bulk_delete":
            await routes.bulk_delete_skill_utterances(
                SKILL_ID,
                BulkDeleteUtterancesRequest(
                    utterance_ids=[UUID(UTTERANCE_ID)]
                ),
                db=db,
                authorization=None,
                principal=None,
            )
        elif mutation == "delete_utterance":
            await routes.delete_skill_utterance(
                SKILL_ID,
                UTTERANCE_ID,
                db=db,
                authorization=None,
                principal=None,
            )
        elif mutation == "add_tool":
            await routes.add_skill_tool(
                SKILL_ID,
                AddSkillToolRequest(tool_id=TOOL_ID),
                db=db,
                authorization=None,
            )
        else:
            await routes.remove_skill_tool(
                SKILL_ID,
                TOOL_ID,
                db=db,
                principal=SimpleNamespace(email="owner@example.com"),
            )

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_NOT_EDITABLE"
    assert "FOR UPDATE NOWAIT" in statements[0]
    db.commit.assert_not_awaited()
    db.rollback.assert_awaited_once()


@pytest.mark.parametrize(
    ("mutation", "expected_detail"),
    [
        ("add", "Agent is being updated. Retry tool connection."),
        ("remove", "Agent is being updated. Retry tool removal."),
    ],
)
async def test_tool_mutations_return_retryable_conflict_when_skill_is_locked(
    mutation, expected_detail
):
    db = AsyncMock()
    lock_error = DBAPIError(
        "SELECT ... FOR UPDATE NOWAIT",
        {},
        SimpleNamespace(sqlstate="55P03"),
        False,
    )
    db.execute.side_effect = lock_error

    with pytest.raises(HTTPException) as exc:
        if mutation == "add":
            await routes.add_skill_tool(
                SKILL_ID,
                AddSkillToolRequest(tool_id=TOOL_ID),
                db=db,
                authorization=None,
            )
        else:
            await routes.remove_skill_tool(
                SKILL_ID,
                TOOL_ID,
                db=db,
                principal=SimpleNamespace(email="owner@example.com"),
            )

    assert exc.value.status_code == 409
    assert exc.value.detail == expected_detail
    db.commit.assert_not_awaited()
    db.rollback.assert_awaited_once()


# ── Deactivated Expert Agents (BTGAI-3776) ──────────────────────────────────

ADMIN = SimpleNamespace(is_super_admin=True, email="admin@example.com")


@pytest.mark.parametrize("status", ["deactivated", " Deactivated "])
def test_deactivated_agents_are_read_only(status):
    with pytest.raises(HTTPException) as exc:
        routes._assert_skill_editable(skill(status))

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_DEACTIVATED"


async def test_super_admin_cannot_edit_a_deactivated_agent():
    db = AsyncMock()
    with patch.object(
        routes,
        "_locking_rows_for_utterance_mutations",
        new=AsyncMock(return_value=(skill("deactivated"), [])),
    ):
        with pytest.raises(HTTPException) as exc:
            await routes.update_skill(
                SKILL_ID,
                UpdateSkillRequest(skill_description="Changed"),
                db=db,
                authorization=None,
                principal=ADMIN,
            )

    assert exc.value.detail["code"] == "SKILL_DEACTIVATED"
    db.commit.assert_not_awaited()


@pytest.mark.parametrize("requested", ["deactivated", "Deactivated"])
async def test_put_cannot_deactivate_an_agent(requested):
    db = AsyncMock()
    row = skill("draft")
    with patch.object(
        routes,
        "_locking_rows_for_utterance_mutations",
        new=AsyncMock(return_value=(row, [])),
    ):
        with pytest.raises(HTTPException) as exc:
            await routes.update_skill(
                SKILL_ID,
                UpdateSkillRequest(status=requested),
                db=db,
                authorization=None,
                principal=None,
            )

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_STATUS_TRANSITION_FORBIDDEN"
    assert row.status == "draft"
    db.commit.assert_not_awaited()


@pytest.mark.parametrize(
    "mutation",
    ["edit_utterance", "bulk_delete", "delete_utterance", "add_tool", "remove_tool"],
)
async def test_guarded_mutation_routes_reject_deactivated_agents(mutation):
    db = AsyncMock()
    db.execute.return_value = SkillLockResult(skill("deactivated"))

    with pytest.raises(HTTPException) as exc:
        if mutation == "edit_utterance":
            await routes.edit_skill_utterance(
                SKILL_ID,
                UTTERANCE_ID,
                EditUtteranceRequest(utterance_text="Updated text"),
                db=db,
                authorization=None,
                principal=None,
            )
        elif mutation == "bulk_delete":
            await routes.bulk_delete_skill_utterances(
                SKILL_ID,
                BulkDeleteUtterancesRequest(utterance_ids=[UUID(UTTERANCE_ID)]),
                db=db,
                authorization=None,
                principal=None,
            )
        elif mutation == "delete_utterance":
            await routes.delete_skill_utterance(
                SKILL_ID, UTTERANCE_ID, db=db, authorization=None, principal=None
            )
        elif mutation == "add_tool":
            await routes.add_skill_tool(
                SKILL_ID, AddSkillToolRequest(tool_id=TOOL_ID), db=db, authorization=None
            )
        else:
            await routes.remove_skill_tool(
                SKILL_ID, TOOL_ID, db=db, principal=SimpleNamespace(email="owner@example.com")
            )

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_DEACTIVATED"
    db.commit.assert_not_awaited()


async def test_a_deactivated_agent_cannot_be_cloned():
    db = AsyncMock()
    db.execute.return_value = SkillLockResult(skill("deactivated"))

    with pytest.raises(HTTPException) as exc:
        await routes.clone_skill(
            SKILL_ID, CloneSkillRequest(), db=db, authorization=None, principal=ADMIN
        )

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_DEACTIVATED"
    db.commit.assert_not_awaited()


async def test_a_deactivated_agent_cannot_be_deleted():
    db = AsyncMock()
    row = skill("deactivated")
    row.deleted_at = None
    db.execute.return_value = SkillLockResult(row)

    with pytest.raises(HTTPException) as exc:
        await routes.delete_skill(SKILL_ID, db=db, authorization=None)

    assert exc.value.status_code == 409
    assert row.deleted_at is None
    db.commit.assert_not_awaited()


async def _run_deactivate(row, *, taken=(), sync=None, commit_error=None):
    """Run deactivate_skill on `row`; returns (db, audit, binding sync, embedding mock)."""
    db = AsyncMock()
    db.execute.return_value = SkillLockResult(row)
    if commit_error is not None:
        db.commit.side_effect = commit_error

    async def name_exists(_db, name, exclude=None):
        return name in taken

    sync = sync or AsyncMock()
    embed = AsyncMock()
    with (
        patch.object(routes, "get_skill_by_id", new=AsyncMock(return_value="saved")),
        patch.object(routes, "audit") as audit,
        patch.object(routes, "_skill_name_exists", name_exists),
        patch.object(routes, "_fetch_utterances", new=AsyncMock(return_value=[])),
        patch.object(routes, "_generate_and_store_embedding", embed),
        patch.object(routes, "sync_skill_binding", sync),
    ):
        await routes.deactivate_skill(SKILL_ID, db=db, principal=ADMIN)
    return db, audit, sync, embed


@pytest.mark.parametrize("status", ["active", "staging", "failed", "draft", "pending"])
async def test_deactivate_works_from_any_live_status(status):
    row = skill(status)

    db, audit, _sync, _embed = await _run_deactivate(row)

    assert row.status == "deactivated"
    assert row.last_updated_by == "admin@example.com"
    db.commit.assert_awaited_once()
    action, actor = audit.call_args.args
    assert (action, actor) == ("skill.deactivate", "admin@example.com")
    assert audit.call_args.kwargs["previous_status"] == status


async def test_deactivate_renames_the_agent_so_its_name_is_free():
    row = skill("active")

    _db, audit, _sync, embed = await _run_deactivate(row)

    assert row.skill_name == "IT support-deprecated"
    assert audit.call_args.kwargs["previous_name"] == "IT support"
    assert audit.call_args.kwargs["skill_name"] == "IT support-deprecated"
    # The embedding is built from the name, so it follows the rename.
    assert embed.await_args.args[2] == "IT support-deprecated"


async def test_deactivate_numbers_the_name_when_the_suffix_is_taken():
    row = skill("active")

    await _run_deactivate(row, taken={"IT support-deprecated", "IT support-deprecated-2"})

    assert row.skill_name == "IT support-deprecated-3"


async def test_deactivate_keeps_a_name_that_already_carries_the_suffix():
    row = skill("draft")
    row.skill_name = "IT support-deprecated"

    _db, _audit, sync, embed = await _run_deactivate(row)

    assert row.skill_name == "IT support-deprecated"
    assert row.status == "deactivated"
    embed.assert_not_awaited()
    sync.assert_not_awaited()


async def test_deactivate_fails_without_changes_when_no_free_name_exists():
    row = skill("active")
    taken = {"IT support-deprecated"} | {f"IT support-deprecated-{n}" for n in range(2, 21)}

    with pytest.raises(routes.HTTPException) as exc:
        await _run_deactivate(row, taken=taken)

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "NO_FREE_DEPRECATED_NAME"


async def test_deactivate_does_not_fail_when_the_embedding_cannot_be_rebuilt():
    row = skill("active")

    _db, _audit, _sync, embed = await _run_deactivate(row)

    # The shared helper only re-raises when asked to; retiring must not ask.
    assert not embed.await_args.kwargs.get("raise_on_error")
    assert row.status == "deactivated"


async def test_deactivate_moves_a_udp_binding_to_the_new_name():
    row = skill("active")
    row.collection_id = "11111111-1111-4111-8111-111111111111"
    row.collection_source = routes.CollectionSource.UDP

    _db, _audit, sync, _embed = await _run_deactivate(row)

    sync.assert_awaited_once()
    assert sync.await_args.args[1] == "IT support-deprecated"


async def test_deactivate_restores_the_binding_when_the_commit_fails():
    row = skill("active")
    row.collection_id = "11111111-1111-4111-8111-111111111111"
    row.collection_source = routes.CollectionSource.UDP

    sync = AsyncMock()
    with pytest.raises(RuntimeError):
        await _run_deactivate(row, sync=sync, commit_error=RuntimeError("commit failed"))

    # Once to follow the rename, once to put the old name back.
    names = [call.args[1] for call in sync.await_args_list]
    assert names == ["IT support-deprecated", "IT support"]


async def test_deactivate_is_idempotent():
    row = skill("deactivated")
    row.skill_name = "IT support"

    db, audit, _sync, embed = await _run_deactivate(row)

    assert row.skill_name == "IT support"
    db.commit.assert_not_awaited()
    audit.assert_not_called()
    embed.assert_not_awaited()


async def test_reactivate_restores_a_draft():
    db = AsyncMock()
    row = skill("deactivated")
    db.execute.return_value = SkillLockResult(row)

    with (
        patch.object(routes, "get_skill_by_id", new=AsyncMock(return_value="saved")),
        patch.object(routes, "audit") as audit,
    ):
        await routes.reactivate_skill(SKILL_ID, db=db, principal=ADMIN)

    assert row.status == "draft"
    db.commit.assert_awaited_once()
    assert audit.call_args.args[0] == "skill.reactivate"


async def test_reactivate_refuses_an_agent_that_is_not_deactivated():
    db = AsyncMock()
    row = skill("active")
    db.execute.return_value = SkillLockResult(row)

    with pytest.raises(HTTPException) as exc:
        await routes.reactivate_skill(SKILL_ID, db=db, principal=ADMIN)

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_NOT_DEACTIVATED"
    assert row.status == "active"
    db.commit.assert_not_awaited()


@pytest.mark.parametrize("handler", ["deactivate_skill", "reactivate_skill"])
async def test_status_change_404s_for_unknown_or_malformed_ids(handler):
    db = AsyncMock()
    db.execute.return_value = SkillLockResult(None)
    for skill_id in (SKILL_ID, "not-a-uuid"):
        with pytest.raises(HTTPException) as exc:
            await getattr(routes, handler)(skill_id, db=db, principal=ADMIN)
        assert exc.value.status_code == 404


def test_deactivate_is_owner_gated_and_reactivate_is_super_admin_only():
    guarded = {}
    for route in routes.router.routes:
        if route.path in (
            "/api/skills/{skill_id}/deactivate",
            "/api/skills/{skill_id}/reactivate",
        ):
            guarded[route.path] = any(
                dep.call is routes._super_admin_only for dep in route.dependant.dependencies
            )
    assert guarded == {
        "/api/skills/{skill_id}/deactivate": False,
        "/api/skills/{skill_id}/reactivate": True,
    }


async def test_delete_locks_the_skill_row_before_checking_its_status():
    """A concurrent deactivation must not slip in between the status check and the delete."""
    db = AsyncMock()
    statements = []

    async def execute(statement, *_args, **_kwargs):
        statements.append(render(statement)[0])
        return SkillLockResult(skill("deactivated"))

    db.execute.side_effect = execute

    with pytest.raises(HTTPException):
        await routes.delete_skill(SKILL_ID, db=db, authorization=None)

    assert "FOR UPDATE" in statements[0]
    db.commit.assert_not_awaited()
