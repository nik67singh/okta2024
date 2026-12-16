"""No two skills in one clone family may share staging or pending (BTGAI-4181)."""
import asyncio
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

import skills.routes as routes

PARENT = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
CLONE = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
SIBLING = uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
GRANDCHILD = uuid.UUID("dddddddd-dddd-dddd-dddd-dddddddddddd")
FAMILY = [PARENT, CLONE, SIBLING, GRANDCHILD]


class FakeScalars:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return FakeScalars(self.rows)


class FakeSession:
    def __init__(self, relatives):
        self.relatives = relatives
        self.statements = []

    async def execute(self, stmt, params=None):
        self.statements.append(stmt)
        return FakeResult(self.relatives)


@pytest.fixture(autouse=True)
def clone_family(monkeypatch):
    """PARENT has clones CLONE and SIBLING; GRANDCHILD is a clone of CLONE."""
    family = list(FAMILY)

    async def resolve(db, skill_id):
        return family

    monkeypatch.setattr(routes, "_resolve_collision_exclusion_set", resolve)
    return family


def skill(skill_id, status, source_skill_id=None):
    return SimpleNamespace(
        skill_id=skill_id,
        skill_name=f"skill-{skill_id.hex[:4]}",
        status=status,
        source_skill_id=source_skill_id,
    )


def check(db, target_skill, target):
    asyncio.run(routes._assert_no_clone_relative_in_status(db, target_skill, target))


def assert_blocked(db, target_skill, target):
    with pytest.raises(HTTPException) as exc:
        check(db, target_skill, target)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "SKILL_CLONE_SAME_STATUS"
    (conflicting,) = [r for r in db.relatives if r.status == target]
    assert exc.value.detail["conflicting_skill_name"] == conflicting.skill_name
    assert conflicting.skill_name in exc.value.detail["message"]


@pytest.mark.parametrize("target", ["staging", "pending"])
def test_clone_cannot_join_parent_status(target):
    assert_blocked(FakeSession([skill(PARENT, target)]), skill(CLONE, "draft", PARENT), target)


@pytest.mark.parametrize("target", ["staging", "pending"])
def test_parent_cannot_join_clone_status(target):
    assert_blocked(FakeSession([skill(CLONE, target, PARENT)]), skill(PARENT, "draft"), target)


@pytest.mark.parametrize("target", ["staging", "pending"])
def test_sibling_cannot_join_sibling_status(target):
    assert_blocked(
        FakeSession([skill(SIBLING, target, PARENT)]), skill(CLONE, "draft", PARENT), target
    )


@pytest.mark.parametrize("target", ["staging", "pending"])
def test_grandchild_cannot_join_grandparent_status(target):
    assert_blocked(
        FakeSession([skill(PARENT, target)]), skill(GRANDCHILD, "draft", CLONE), target
    )


@pytest.mark.parametrize("target", ["staging", "pending"])
def test_grandparent_cannot_join_grandchild_status(target):
    assert_blocked(
        FakeSession([skill(GRANDCHILD, target, CLONE)]), skill(PARENT, "draft"), target
    )


def test_promotion_allowed_when_relatives_hold_other_statuses():
    db = FakeSession([skill(PARENT, "active"), skill(SIBLING, "draft", PARENT)])
    check(db, skill(CLONE, "draft", PARENT), "staging")


def test_whole_family_is_locked_and_soft_deleted_ignored():
    db = FakeSession([])
    check(db, skill(CLONE, "draft", PARENT), "staging")
    (stmt,) = db.statements
    sql = str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    assert "deleted_at IS NULL" in sql
    assert "FOR UPDATE NOWAIT" in sql
    for relative in (PARENT, SIBLING, GRANDCHILD):
        assert relative.hex in sql.replace("-", "")
    # The skill itself is already locked by the caller and is not a relative of itself.
    assert CLONE.hex not in sql.replace("-", "")


def test_skill_without_relatives_is_not_queried(clone_family):
    clone_family[:] = [PARENT]
    db = FakeSession([])
    check(db, skill(PARENT, "draft"), "staging")
    assert db.statements == []


@pytest.mark.parametrize("target", ["draft", "active"])
def test_other_targets_are_not_checked(target):
    db = FakeSession([skill(PARENT, target)])
    check(db, skill(CLONE, "staging", PARENT), target)
    assert db.statements == []
