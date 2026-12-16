"""BTGAI-3999: making a coworker skill active (replacing its active parent) or a draft.

The routes are exercised with the DB layer faked at the statement boundary: the two row locks come
back from a queue, and every helper that would touch the database (owner lookup, embedding,
rag binding) is patched so the assertions are about the activation's own logic - order of the
rename, who ends up owning the agent, and that a failure leaves nothing committed.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from fastapi import HTTPException

from skills import routes

routes_real_deprecated_name_for = routes._deprecated_name_for

CLONE_ID = "00000000-0000-4000-8000-0000000000c1"
PARENT_ID = "00000000-0000-4000-8000-0000000000a1"
ADMIN = SimpleNamespace(
    is_super_admin=True, email="admin@example.com", user_id=UUID(int=99)
)


def skill(skill_id, name, status, **extra):
    fields = dict(
        skill_id=UUID(skill_id),
        skill_name=name,
        skill_description="Handles sales contracts",
        status=status,
        source_skill_id=None,
        collection_id=None,
        collection_source=None,
        last_updated_by=None,
        updated_at=None,
    )
    fields.update(extra)
    return SimpleNamespace(**fields)


def owner(email, n):
    return SimpleNamespace(email=email, user_id=UUID(int=n))


class Result:
    def __init__(self, row):
        self.row = row

    def scalar_one_or_none(self):
        return self.row


def make_db(skill_row, parent_row):
    """Rows come back in the order the route locks them: the skill, then its parent."""
    db = AsyncMock()
    # add() is synchronous on a real AsyncSession; it stages the skill_audit_log rows.
    db.add = MagicMock()
    queue = [Result(skill_row), Result(parent_row)]

    async def execute(statement, *_a, **_k):
        return queue.pop(0) if queue else Result(None)

    db.execute.side_effect = execute
    return db


def _results(*rows):
    """An async `execute` that hands back `rows` one per call."""
    queue = list(rows)

    async def execute(*_args, **_kwargs):
        return queue.pop(0)

    return execute


@pytest.fixture
def world():
    """Patched collaborators plus a record of the order in which names/statuses were set."""
    skill_row = skill(CLONE_ID, "sales-clone", "draft", source_skill_id=UUID(PARENT_ID))
    parent_row = skill(PARENT_ID, "sales", "active")
    events = []

    db = make_db(skill_row, parent_row)

    async def flush():
        events.append(
            (parent_row.skill_name, parent_row.status, skill_row.skill_name, skill_row.status)
        )

    db.flush.side_effect = flush

    owners = {
        PARENT_ID: [owner("old@example.com", 1), owner("shared@example.com", 2)],
        CLONE_ID: [owner("shared@example.com", 2), owner("new@example.com", 3)],
    }
    granted = []

    async def grant(_db, user_id, entity_type, entity_id, granted_by, role="owner"):
        granted.append((user_id, entity_id, granted_by))
        return True

    patches = {
        "_deprecated_name_for": AsyncMock(return_value="sales-deprecated"),
        "_skill_name_exists": AsyncMock(return_value=False),
        "active_owners_by_entity": AsyncMock(return_value=owners),
        "grant_entity_owner": grant,
        "_fetch_utterances": AsyncMock(
            return_value=[SimpleNamespace(utterance_text="Need an NDA")]
        ),
        "_generate_and_store_embedding": AsyncMock(),
        "sync_skill_binding": AsyncMock(),
        "get_skill_by_id": AsyncMock(return_value="saved"),
        "audit": MagicMock(),
    }
    started = [patch.object(routes, name, new=value) for name, value in patches.items()]
    for p in started:
        p.start()
    yield SimpleNamespace(
        db=db, skill=skill_row, parent=parent_row, events=events, granted=granted, mocks=patches
    )
    for p in started:
        p.stop()


async def activate(world, skill_id=CLONE_ID):
    return await routes.activate_skill(skill_id, db=world.db, principal=ADMIN)


def final_state(world):
    return (
        world.skill.skill_name,
        world.skill.status,
        world.parent.skill_name,
        world.parent.status,
    )


# ── activate: a draft that replaces its active parent ───────────────────────


async def test_the_skill_takes_the_parents_name_and_the_parent_is_deactivated(world):
    assert await activate(world) == "saved"

    assert final_state(world) == ("sales", "active", "sales-deprecated", "deactivated")
    assert world.skill.last_updated_by == world.parent.last_updated_by == ADMIN.email
    world.db.commit.assert_awaited_once()
    world.db.rollback.assert_not_awaited()


async def test_the_parent_is_renamed_and_flushed_before_the_skill_takes_its_name(world):
    await activate(world)

    # Names are unique: at the first flush the parent has left the name and the skill has not
    # taken it; only at the second do they hold their final names.
    assert world.events[0] == ("sales-deprecated", "deactivated", "sales-clone", "draft")
    assert world.events[1] == ("sales-deprecated", "deactivated", "sales", "active")


async def test_the_clone_suffix_is_gone_because_the_parents_name_replaces_it(world):
    world.skill.skill_name = "sales-clone-3"

    await activate(world)

    assert world.skill.skill_name == "sales"


async def test_owners_are_the_union_of_both_agents(world):
    await activate(world)

    # shared@ and new@ already own the skill; only old@ is carried over.
    assert world.granted == [(UUID(int=1), CLONE_ID, ADMIN.user_id)]
    assert world.mocks["audit"].call_args.kwargs["owners_carried_over"] == ["old@example.com"]


async def test_the_embedding_is_rebuilt_for_the_new_name(world):
    await activate(world)

    store = world.mocks["_generate_and_store_embedding"]
    assert store.await_args.args[2:4] == ("sales", "Handles sales contracts")
    assert store.await_args.kwargs["utterances"] == ["Need an NDA"]
    assert store.await_args.kwargs["raise_on_error"] is True


async def test_the_activation_is_audited_with_both_agents(world):
    await activate(world)

    action, actor = world.mocks["audit"].call_args.args
    kwargs = world.mocks["audit"].call_args.kwargs
    assert (action, actor) == ("skill.activate", ADMIN.email)
    assert kwargs["target_id"] == CLONE_ID
    assert kwargs["replaced_skill_id"] == PARENT_ID
    assert kwargs["replaced_skill_renamed_to"] == "sales-deprecated"
    assert kwargs["previous_name"] == "sales-clone"
    assert kwargs["previous_status"] == "draft"


async def test_the_activation_stages_an_audit_row_for_both_agents(world):
    await activate(world)

    activated, retired = [call.args[0] for call in world.db.add.call_args_list]
    assert (activated.skill_id, activated.action) == (UUID(CLONE_ID), "skill.activate")
    assert activated.changed_by == ADMIN.email
    assert activated.changes == {
        "status": {"from": "draft", "to": "active"},
        "skill_name": {"from": "sales-clone", "to": "sales"},
        "replaced_skill_id": PARENT_ID,
        "owners": {"added": ["old@example.com"], "removed": []},
    }
    assert (retired.skill_id, retired.action) == (UUID(PARENT_ID), "skill.deactivate")
    assert retired.changes == {
        "status": {"from": "active", "to": "deactivated"},
        "skill_name": {"from": "sales", "to": "sales-deprecated"},
        "replaced_by_skill_id": CLONE_ID,
    }


@pytest.mark.parametrize("status", ["draft", "pending"])
async def test_any_pre_live_status_can_be_made_active(world, status):
    world.skill.status = status

    await activate(world)

    assert final_state(world) == ("sales", "active", "sales-deprecated", "deactivated")


async def test_a_kendra_agent_touches_no_rag_binding(world):
    world.skill.collection_source = "Kendra"
    world.parent.collection_source = "Kendra"

    await activate(world)

    world.mocks["sync_skill_binding"].assert_not_awaited()


async def test_a_udp_binding_moves_to_the_skill_and_the_parent_keeps_its_own(world):
    world.skill.collection_id = UUID(int=7)
    world.skill.collection_source = routes.CollectionSource.UDP
    world.parent.collection_source = routes.CollectionSource.UDP
    world.parent.collection_id = UUID(int=8)

    await activate(world)

    binds = world.mocks["sync_skill_binding"].await_args_list
    assert binds[0].args[:3] == (world.skill.skill_id, "sales", str(UUID(int=7)))
    # The parent is not unbound: reactivating it only flips its status, so it would otherwise
    # come back as a draft whose collection resolves to nothing.
    assert binds[1].args[:3] == (world.parent.skill_id, "sales-deprecated", str(UUID(int=8)))
    assert len(binds) == 2


async def test_a_failed_commit_restores_every_binding_that_moved(world):
    world.skill.collection_id = UUID(int=7)
    world.skill.collection_source = routes.CollectionSource.UDP
    world.parent.collection_id = UUID(int=8)
    world.parent.collection_source = routes.CollectionSource.UDP
    world.db.commit.side_effect = RuntimeError("commit failed")

    with pytest.raises(HTTPException):
        await activate(world)

    binds = world.mocks["sync_skill_binding"].await_args_list
    # forward: skill then parent; restore, newest first: parent back to "sales", skill back to
    # "sales-clone".
    assert [b.args[1] for b in binds] == [
        "sales",
        "sales-deprecated",
        "sales",
        "sales-clone",
    ]
    assert binds[2].args[0] == world.parent.skill_id
    assert binds[3].args[0] == world.skill.skill_id
    world.mocks["audit"].assert_not_called()


async def test_a_failure_in_the_second_sync_restores_the_first(world):
    world.skill.collection_id = UUID(int=7)
    world.skill.collection_source = routes.CollectionSource.UDP
    world.parent.collection_id = UUID(int=8)
    world.parent.collection_source = routes.CollectionSource.UDP
    calls = []

    async def flaky(*args):
        calls.append(args[1])
        if len(calls) == 2:
            raise RuntimeError("rag db down")

    world.mocks["sync_skill_binding"].side_effect = flaky

    with pytest.raises(HTTPException):
        await activate(world)

    # skill synced, parent failed, then the skill is put back under its old name.
    assert calls == ["sales", "sales-deprecated", "sales-clone"]
    world.db.commit.assert_not_awaited()
    world.mocks["audit"].assert_not_called()


async def test_a_failed_restore_is_logged_and_does_not_hide_the_original_error(world):
    world.skill.collection_id = UUID(int=7)
    world.skill.collection_source = routes.CollectionSource.UDP
    world.parent.collection_id = UUID(int=8)
    world.parent.collection_source = routes.CollectionSource.UDP
    world.db.commit.side_effect = RuntimeError("commit failed")
    # Two forward syncs succeed; the first restore fails; the second restore still runs.
    world.mocks["sync_skill_binding"].side_effect = [
        None,
        None,
        RuntimeError("restore failed"),
        None,
    ]

    with pytest.raises(HTTPException) as exc:
        await activate(world)

    assert exc.value.status_code == 500
    assert exc.value.detail == "Failed to make the skill active"
    # A failed restore must not stop the remaining ones.
    assert world.mocks["sync_skill_binding"].await_count == 4


# ── activate: nothing to replace ────────────────────────────────────────────


@pytest.mark.parametrize("parent_status", ["draft", "deactivated", "pending"])
async def test_a_parent_that_is_not_active_is_left_alone(world, parent_status):
    world.parent.status = parent_status

    await activate(world)

    assert world.skill.status == "active"
    assert world.parent.status == parent_status
    assert world.parent.skill_name == "sales"
    assert world.granted == []


async def test_an_inactive_parent_still_lets_the_clone_suffix_go(world):
    world.parent.status = "deactivated"
    world.parent.skill_name = "sales-deprecated"
    world.db.execute.side_effect = _results(
        Result(world.skill), Result(world.parent), Result(None)
    )

    await activate(world)

    assert world.skill.skill_name == "sales"
    world.mocks["_generate_and_store_embedding"].assert_awaited_once()


async def test_the_suffix_is_kept_when_the_shorter_name_is_taken(world):
    world.parent.status = "deactivated"
    world.mocks["_skill_name_exists"].return_value = True

    await activate(world)

    assert world.skill.skill_name == "sales-clone"
    assert world.skill.status == "active"
    world.mocks["_generate_and_store_embedding"].assert_not_awaited()


async def test_a_missing_parent_does_not_block_activation(world):
    # skill lookup, parent lookup (gone), then the name lock.
    world.db.execute.side_effect = _results(
        Result(world.skill), Result(None), Result(None)
    )

    await activate(world)

    assert world.skill.status == "active"


async def test_a_skill_without_a_parent_is_simply_activated(world):
    world.skill.source_skill_id = None
    world.skill.skill_name = "standalone"
    world.db.execute.side_effect = _results(Result(world.skill), Result(None))

    await activate(world)

    assert (world.skill.skill_name, world.skill.status) == ("standalone", "active")
    world.mocks["_generate_and_store_embedding"].assert_not_awaited()
    assert world.mocks["audit"].call_args.kwargs["replaced_skill_id"] is None


async def test_activating_an_active_skill_changes_nothing(world):
    world.skill.status = "active"

    assert await activate(world) == "saved"

    assert world.parent.status == "active"
    world.db.commit.assert_not_awaited()
    world.mocks["audit"].assert_not_called()


@pytest.mark.parametrize(
    ("status", "code"),
    [
        ("deactivated", "SKILL_DEACTIVATED"),
        ("archived", "STATUS_NOT_ACTIVATABLE"),
        ("disabled", "STATUS_NOT_ACTIVATABLE"),
    ],
)
async def test_statuses_that_cannot_be_activated_are_refused(world, status, code):
    world.skill.status = status
    before = final_state(world)

    with pytest.raises(HTTPException) as exc:
        await activate(world)

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == code
    assert final_state(world) == before
    world.db.commit.assert_not_awaited()


@pytest.mark.parametrize("skill_id", ["not-a-uuid", "00000000-0000-4000-8000-00000000dead"])
async def test_an_unknown_skill_is_a_404(world, skill_id):
    world.db.execute.side_effect = _results(Result(None))

    with pytest.raises(HTTPException) as exc:
        await activate(world, skill_id)

    assert exc.value.status_code == 404


async def test_a_failed_embedding_rolls_everything_back(world):
    world.mocks["_generate_and_store_embedding"].side_effect = RuntimeError("model down")

    with pytest.raises(HTTPException) as exc:
        await activate(world)

    assert exc.value.status_code == 500
    world.db.commit.assert_not_awaited()
    world.db.rollback.assert_awaited()
    world.mocks["audit"].assert_not_called()


async def test_a_concurrent_edit_is_a_retryable_conflict(world):
    from sqlalchemy.exc import DBAPIError

    world.db.execute.side_effect = DBAPIError(
        "SELECT ... FOR UPDATE NOWAIT", {}, SimpleNamespace(sqlstate="55P03"), False
    )

    with pytest.raises(HTTPException) as exc:
        await activate(world)

    assert exc.value.status_code == 409
    assert "Retry" in exc.value.detail


# ── make draft ──────────────────────────────────────────────────────────────


async def make_draft(world):
    return await routes.make_skill_draft(CLONE_ID, db=world.db, principal=ADMIN)


@pytest.mark.parametrize("status", ["active", "pending", "staging"])
async def test_a_live_or_review_skill_can_be_made_a_draft(world, status):
    world.skill.status = status

    assert await make_draft(world) == "saved"

    assert world.skill.status == "draft"
    assert world.skill.last_updated_by == ADMIN.email
    world.db.commit.assert_awaited_once()
    action, actor = world.mocks["audit"].call_args.args
    assert (action, actor) == ("skill.make_draft", ADMIN.email)
    assert world.mocks["audit"].call_args.kwargs["previous_status"] == status
    [row] = [call.args[0] for call in world.db.add.call_args_list]
    assert row.action == "skill.make_draft"
    assert row.changes == {"status": {"from": status, "to": "draft"}}


async def test_making_a_draft_leaves_name_parent_and_owners_alone(world):
    world.skill.status = "active"
    world.skill.skill_name = "sales"

    await make_draft(world)

    assert world.skill.skill_name == "sales"
    assert world.skill.source_skill_id == UUID(PARENT_ID)
    assert world.granted == []
    world.mocks["_generate_and_store_embedding"].assert_not_awaited()


async def test_a_draft_is_returned_unchanged(world):
    assert await make_draft(world) == "saved"

    world.db.commit.assert_not_awaited()
    world.mocks["audit"].assert_not_called()
    world.db.add.assert_not_called()


@pytest.mark.parametrize(
    ("status", "code"),
    [
        ("deactivated", "SKILL_DEACTIVATED"),
        ("archived", "STATUS_NOT_DRAFTABLE"),
        ("disabled", "STATUS_NOT_DRAFTABLE"),
    ],
)
async def test_statuses_that_cannot_become_a_draft_are_refused(world, status, code):
    world.skill.status = status

    with pytest.raises(HTTPException) as exc:
        await make_draft(world)

    assert exc.value.detail["code"] == code
    assert world.skill.status == status
    world.db.commit.assert_not_awaited()


# ── mark failed ─────────────────────────────────────────────────────────────


async def mark_failed(world):
    return await routes.mark_skill_failed(CLONE_ID, db=world.db, principal=ADMIN)


async def test_a_skill_in_review_can_be_marked_failed(world):
    world.skill.status = "pending"

    assert await mark_failed(world) == "saved"

    assert world.skill.status == "failed"
    assert world.skill.last_updated_by == ADMIN.email
    world.db.commit.assert_awaited_once()
    action, actor = world.mocks["audit"].call_args.args
    assert (action, actor) == ("skill.mark_failed", ADMIN.email)
    assert world.mocks["audit"].call_args.kwargs["previous_status"] == "pending"
    [row] = [call.args[0] for call in world.db.add.call_args_list]
    assert row.action == "skill.mark_failed"
    assert row.changes == {"status": {"from": "pending", "to": "failed"}}


async def test_a_failed_skill_is_returned_unchanged(world):
    world.skill.status = "failed"

    assert await mark_failed(world) == "saved"

    world.db.commit.assert_not_awaited()
    world.mocks["audit"].assert_not_called()


@pytest.mark.parametrize("status", ["draft", "staging", "active", "deactivated"])
async def test_only_a_skill_in_review_can_be_marked_failed(world, status):
    world.skill.status = status

    with pytest.raises(HTTPException) as exc:
        await mark_failed(world)

    assert exc.value.detail["code"] == "STATUS_NOT_FAILABLE"
    assert world.skill.status == status
    world.db.commit.assert_not_awaited()


# ── helpers ─────────────────────────────────────────────────────────────────


async def test_the_deprecated_name_skips_taken_names():
    taken = {"sales-deprecated", "sales-deprecated-2"}

    async def name_exists(_db, name, exclude=None):
        return name in taken

    with patch.object(routes, "_skill_name_exists", name_exists):
        assert await routes._deprecated_name_for(AsyncMock(), "sales") == "sales-deprecated-3"


async def test_the_deprecated_name_gives_up_rather_than_looping():
    async def always(_db, name, exclude=None):
        return True

    with patch.object(routes, "_skill_name_exists", always):
        with pytest.raises(HTTPException) as exc:
            await routes._deprecated_name_for(AsyncMock(), "sales")

    assert exc.value.detail["code"] == "NO_FREE_DEPRECATED_NAME"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("sales-clone", "sales"),
        ("sales-clone-2", "sales"),
        ("sales-clone-12", "sales"),
        ("my-clone-clone", "my-clone"),
        ("a-b-clone", "a-b"),
        ("sales", "sales"),
        ("sales-cloned", "sales-cloned"),
        ("sales-clone-x", "sales-clone-x"),
        ("clone", "clone"),
        ("-clone", "-clone"),
    ],
)
def test_only_the_generated_clone_suffix_is_stripped(name, expected):
    assert routes._without_clone_suffix(name) == expected


@pytest.mark.parametrize("path", ["activate", "make-draft", "mark-failed"])
def test_the_status_routes_are_super_admin_only(path):
    guarded = [
        any(dep.call is routes._super_admin_only for dep in route.dependant.dependencies)
        for route in routes.router.routes
        if route.path == f"/api/skills/{{skill_id}}/{path}"
    ]
    assert guarded == [True]


# ── a rolled-back row must not be read (real AsyncSession expires it) ───────


class ExpiringRow(SimpleNamespace):
    """Stands in for an ORM row after rollback: touching a loaded column raises, as an async
    session does when it tries to lazy-load it."""

    expired = False

    def __getattribute__(self, name):
        if name == "status" and object.__getattribute__(self, "expired"):
            raise RuntimeError("MissingGreenlet: attribute expired by rollback")
        return super().__getattribute__(name)


def expiring(world):
    row = ExpiringRow(**vars(world.skill))
    row.status = "archived"
    world.db.rollback.side_effect = lambda: setattr(row, "expired", True)
    world.db.execute.side_effect = _results(Result(row))
    return row


async def test_refusing_an_unactivatable_status_does_not_read_the_expired_row(world):
    expiring(world)

    with pytest.raises(HTTPException) as exc:
        await activate(world)

    assert exc.value.detail["code"] == "STATUS_NOT_ACTIVATABLE"
    assert "archived" in exc.value.detail["message"]


async def test_refusing_an_undraftable_status_does_not_read_the_expired_row(world):
    expiring(world)

    with pytest.raises(HTTPException) as exc:
        await make_draft(world)

    assert exc.value.detail["code"] == "STATUS_NOT_DRAFTABLE"
    assert "archived" in exc.value.detail["message"]


async def test_reactivating_a_live_skill_does_not_read_the_expired_row(world):
    row = expiring(world)
    row.status = "active"

    with pytest.raises(HTTPException) as exc:
        await routes.reactivate_skill(CLONE_ID, db=world.db, principal=ADMIN)

    assert exc.value.detail["code"] == "SKILL_NOT_DEACTIVATED"
    assert "active" in exc.value.detail["message"]


# ── names must fit skill.skill_name VARCHAR(100) ────────────────────────────


@pytest.mark.parametrize("length", [5, 80, 89, 90, 100])
async def test_the_retirement_name_always_fits_the_column(length):
    async def free(_db, name, exclude=None):
        return False

    with patch.object(routes, "_skill_name_exists", free):
        name = await routes._deprecated_name_for(AsyncMock(), "x" * length)

    assert len(name) <= routes.SKILL_NAME_MAX_LENGTH
    assert name.endswith("-deprecated")


async def test_a_numbered_retirement_name_still_fits_the_column():
    taken = {"x" * 89 + "-deprecated"}

    async def exists(_db, name, exclude=None):
        return name in taken or (name.endswith("-deprecated") and len(name) == 100)

    with patch.object(routes, "_skill_name_exists", exists):
        name = await routes._deprecated_name_for(AsyncMock(), "x" * 100)

    assert len(name) <= routes.SKILL_NAME_MAX_LENGTH
    assert name.endswith("-deprecated-2")


async def test_an_already_suffixed_name_is_renumbered_not_doubled():
    # The parent is itself named "sales-deprecated" (a reactivated, once-retired agent). Its name
    # is going to the clone, so it must move to the next free number rather than keep the name or
    # become "sales-deprecated-deprecated".
    taken = {"sales-deprecated"}

    async def name_exists(_db, name, exclude=None):
        return name in taken

    with patch.object(routes, "_skill_name_exists", name_exists):
        assert await routes._deprecated_name_for(AsyncMock(), "sales-deprecated") == (
            "sales-deprecated-2"
        )
        assert await routes._deprecated_name_for(AsyncMock(), "sales-deprecated-4") == (
            "sales-deprecated-2"
        )


async def test_a_parent_named_with_the_suffix_hands_its_name_to_the_clone(world):
    world.parent.skill_name = "sales-deprecated"
    taken = {"sales-deprecated"}

    async def name_exists(_db, name, exclude=None):
        return name in taken

    # The fixture stubs the picker; put the real one back for this test.
    with (
        patch.object(routes, "_deprecated_name_for", routes_real_deprecated_name_for),
        patch.object(routes, "_skill_name_exists", name_exists),
    ):
        await activate(world)

    assert final_state(world) == (
        "sales-deprecated",
        "active",
        "sales-deprecated-2",
        "deactivated",
    )


async def test_each_candidate_name_is_locked_before_it_is_checked():
    events = []
    taken = {"sales-deprecated"}

    async def lock(_db, name):
        events.append(("lock", name))

    async def exists(_db, name, exclude=None):
        events.append(("check", name))
        return name in taken

    with (
        patch.object(routes, "_lock_skill_name", lock),
        patch.object(routes, "_skill_name_exists", exists),
    ):
        assert await routes._deprecated_name_for(AsyncMock(), "sales") == "sales-deprecated-2"

    assert events == [
        ("lock", "sales-deprecated"),
        ("check", "sales-deprecated"),
        ("lock", "sales-deprecated-2"),
        ("check", "sales-deprecated-2"),
    ]


async def test_two_names_trimmed_to_the_same_candidate_lock_that_candidate():
    # Two valid names that differ only after the trim point both become the same 100-character
    # "...-deprecated" name. The lock has to be on that name, or the two retirements would not
    # exclude each other.
    locked = []

    async def lock(_db, name):
        locked.append(name)

    with (
        patch.object(routes, "_lock_skill_name", lock),
        patch.object(routes, "_skill_name_exists", AsyncMock(return_value=False)),
    ):
        first = await routes._deprecated_name_for(AsyncMock(), "x" * 89 + "-alpha")
        second = await routes._deprecated_name_for(AsyncMock(), "x" * 89 + "-beta")

    assert first == second == "x" * 89 + "-deprecated"
    assert locked == [first, second]
