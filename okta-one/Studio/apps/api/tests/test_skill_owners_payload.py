"""Tests for the `owners` field embedded in skill read payloads.

Covers middleware.rbac.active_owners_by_entity and the SkillResponse plumbing that consumes it.
The three routes that build a SkillResponse (GET /api/skills, GET /api/skills/{id},
POST /api/skills) all reach the owner list through this one helper, so pinning the helper plus
the row->schema conversion covers the field on every surface without standing up a fake for the
whole catalog read — which issues a dozen unrelated statements and would assert its own setup.

Two groups earn their keep:

* **the deactivated-holder divergence.** This helper deliberately filters to active holders while
  list_entity_owners deliberately does not, because one list is displayed and the other is
  revoked from. Nothing else states that; if someone "unifies" the two, the pinned pair below is
  what fails.
* **one round trip for N ids.** The catalog read embeds owners for a whole page, so the helper
  has to stay a single `= ANY(uuid[])` statement rather than degrading to a query per skill as
  the Expert Agent count grows.

SQL is rendered through tests/sqlcapture so assertions read the Postgres spelling, matching the
other RBAC test files. The real enum casts and index use are exercised against live Postgres by
scripts/local/verify_rbac_local.py, not here.
"""
import uuid
from types import SimpleNamespace

import pytest

import middleware.rbac as rbac
from enums import StudioEntityType
from schemas import SkillOwnerResponse, SkillResponse
from skills.routes import _owner_entries
from tests.sqlcapture import render

SKILL_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
SKILL_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
SKILL_C = "cccccccc-cccc-cccc-cccc-cccccccccccc"

OWNER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
SECOND_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")


def owner_row(
    entity_id=SKILL_A,
    user_id=OWNER_ID,
    email="owner@okta.com",
    display_name="Owner One",
    status="active",
):
    """A row as the driver hands back active_owners_by_entity's SELECT."""
    return SimpleNamespace(
        entity_id=uuid.UUID(str(entity_id)),
        user_id=user_id,
        email=email,
        display_name=display_name,
        status=status,
    )


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    """Captures the statements issued, and hands back whatever rows the test configured.

    Deliberately does no filtering of its own. The active-holder and revoked-grant predicates
    belong to Postgres, so the tests below assert that the STATEMENT carries them rather than
    reimplementing them here and then "verifying" the reimplementation.
    """

    def __init__(self, rows=None):
        self.rows = rows or []
        self.sql, self.params = [], []

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)
        self.sql.append(sql)
        self.params.append(bound)
        return FakeResult(self.rows)


async def owners_for(session, entity_ids, entity_type=StudioEntityType.Skill):
    return await rbac.active_owners_by_entity(session, entity_type, entity_ids)


# ── grouping ─────────────────────────────────────────────────────────────────


async def test_groups_owners_by_entity_id():
    session = FakeSession(
        rows=[
            owner_row(entity_id=SKILL_A),
            owner_row(entity_id=SKILL_A, user_id=SECOND_ID, email="second@okta.com"),
            owner_row(entity_id=SKILL_B, user_id=SECOND_ID, email="second@okta.com"),
        ]
    )

    grouped = await owners_for(session, [SKILL_A, SKILL_B])

    assert sorted(grouped) == sorted([SKILL_A, SKILL_B])
    assert [r.email for r in grouped[SKILL_A]] == ["owner@okta.com", "second@okta.com"]
    assert [r.email for r in grouped[SKILL_B]] == ["second@okta.com"]


async def test_keys_are_strings_so_callers_can_look_up_by_a_path_param():
    """The route has skill_id as a str; a UUID key would silently never match it."""
    session = FakeSession(rows=[owner_row(entity_id=SKILL_A)])

    grouped = await owners_for(session, [SKILL_A])

    assert set(grouped) == {SKILL_A}
    assert all(isinstance(key, str) for key in grouped)


async def test_an_entity_with_no_owner_is_absent_rather_than_an_empty_list():
    """Callers default the miss to []. Absent vs present-and-empty must not both be reachable."""
    session = FakeSession(rows=[owner_row(entity_id=SKILL_A)])

    grouped = await owners_for(session, [SKILL_A, SKILL_B])

    assert SKILL_B not in grouped
    assert _owner_entries(grouped.get(SKILL_B, [])) == []


# ── the predicates that make it the DISPLAY list ─────────────────────────────


async def test_asks_postgres_for_active_holders_only():
    session = FakeSession()
    await owners_for(session, [SKILL_A])

    sql = session.sql[0]
    assert "u.status =" in sql
    assert "ra.role =" in sql
    assert "ra.revoked_at IS NULL" in sql


async def test_it_differs_from_the_management_list_on_deactivated_holders():
    """The load-bearing divergence, stated in one place: this list is displayed, that one is
    revoked from. A deactivated holder must appear in list_entity_owners and not here.
    """
    display = FakeSession()
    await owners_for(display, [SKILL_A])

    management = FakeSession()
    await rbac.list_entity_owners(management, StudioEntityType.Skill, SKILL_A)

    assert "u.status =" in display.sql[0]
    assert "u.status =" not in management.sql[0]


# ── one round trip ───────────────────────────────────────────────────────────


async def test_one_statement_however_many_entities():
    session = FakeSession()
    await owners_for(session, [SKILL_A, SKILL_B, SKILL_C])

    assert len(session.sql) == 1
    # `= ANY(uuid[])`, not an IN with one bind per element — the round trip count and the
    # statement shape have to stay fixed as the catalog grows.
    assert "ANY (" in session.sql[0]
    assert " IN (" not in session.sql[0]
    assert len(session.params[0]["owner_entity_ids"]) == 3


async def test_binds_a_real_list_not_a_postgres_array_literal():
    """asyncpg infers the parameter type from the CAST and raises DataError on a "{a,b}" string."""
    session = FakeSession()
    await owners_for(session, [SKILL_A, SKILL_B])

    bound = session.params[0]["owner_entity_ids"]
    assert isinstance(bound, list)
    assert bound == [uuid.UUID(SKILL_A), uuid.UUID(SKILL_B)]


# ── degrading rather than failing ────────────────────────────────────────────


async def test_an_empty_list_issues_no_query():
    session = FakeSession()

    assert await owners_for(session, []) == {}
    assert session.sql == []


async def test_a_non_list_is_refused_without_a_query():
    """A bare str would otherwise iterate per character and bind 36 garbage ids."""
    session = FakeSession()

    assert await owners_for(session, SKILL_A) == {}
    assert await owners_for(session, None) == {}
    assert session.sql == []


async def test_drops_ids_that_are_not_uuids():
    """They cannot name a live entity, and the driver raises on a non-uuid in a uuid[] bind."""
    session = FakeSession()
    await owners_for(session, [SKILL_A, "not-a-uuid", None])

    assert session.params[0]["owner_entity_ids"] == [uuid.UUID(SKILL_A)]


async def test_all_ids_unparseable_issues_no_query():
    session = FakeSession()

    assert await owners_for(session, ["not-a-uuid", ""]) == {}
    assert session.sql == []


# ── row -> schema ────────────────────────────────────────────────────────────


def test_converts_rows_to_owner_entries():
    entries = _owner_entries([owner_row(), owner_row(user_id=SECOND_ID, email="b@okta.com")])

    assert entries == [
        SkillOwnerResponse(
            user_id=str(OWNER_ID),
            email="owner@okta.com",
            display_name="Owner One",
            status="active",
        ),
        SkillOwnerResponse(
            user_id=str(SECOND_ID),
            email="b@okta.com",
            display_name="Owner One",
            status="active",
        ),
    ]


def test_stringifies_the_user_id_for_json():
    assert _owner_entries([owner_row()])[0].user_id == str(OWNER_ID)


def test_tolerates_an_owner_with_no_display_name():
    """display_name is nullable — a user provisioned by a co-owner grant has never signed in."""
    entries = _owner_entries([owner_row(display_name=None)])

    assert entries[0].display_name is None


# ── the field on SkillResponse ───────────────────────────────────────────────


def _skill_response(**overrides):
    fields = dict(
        skill_id=SKILL_A,
        skill_name="Password Reset",
        skill_description="Resets a password",
        created_at="2026-08-01T00:00:00",
        updated_at="2026-08-01T00:00:00",
    )
    fields.update(overrides)
    return SkillResponse(**fields)


def test_owners_defaults_to_empty_not_null():
    """A skill with no owners must serialise `[]`, so the UI never has to handle null."""
    assert _skill_response().owners == []
    assert _skill_response().model_dump()["owners"] == []


def test_owners_round_trips_through_the_response_model():
    resp = _skill_response(owners=_owner_entries([owner_row()]))

    dumped = resp.model_dump()["owners"]
    assert dumped == [
        {
            "user_id": str(OWNER_ID),
            "email": "owner@okta.com",
            "display_name": "Owner One",
            "status": "active",
        }
    ]


def test_the_default_is_not_shared_between_responses():
    """A mutable default_factory, not a literal [] — one skill's owners must not leak to another."""
    first, second = _skill_response(), _skill_response()
    first.owners.append(_owner_entries([owner_row()])[0])

    assert second.owners == []
