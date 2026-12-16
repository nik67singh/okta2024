"""Owner provisioning followed by first login — the seam between skills/routes.py and
middleware/rbac.py that neither existing RBAC test file connects.

_reconcile_skill_owners (skills/routes.py, exercised in isolation by test_skill_owners_write.py)
can name an owner by email alone via provision_user_by_email: a bare studio_user row lands with
`user_sub` NULL, no login required. That person's FIRST real login is resolve_principal's OTHER
provisioning path — provision_user upserts ON CONFLICT (email), so it lands on the very same row
and links `user_sub` to it rather than creating a second identity. resolve_principal's own
docstring names this the "repair path" for a row whose user_sub is NULL.

test_rbac_admin_routes.py's and test_rbac_entity_owners.py's FakeSessions always resolve an
existing user_sub, so neither can exercise that repair path. This file's FakeSession keeps real
table state (studio_user, studio_role_assignment) across both calls instead of returning
per-statement fixtures, because the whole point under test is that the SAME row a grant created
is what a later login finds.
"""
import uuid
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import middleware.rbac as rbac
import rbac_routes
import skills.routes as skill_routes
from database import get_db
from tests.sqlcapture import render

CALLER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")

NEW_OWNER_EMAIL = "dave@okta.com"
# Presented on Dave's first real login, well after the grant — and never recorded by it.
NEW_OWNER_SUB = "00uDave"
NEW_OWNER_NAME = "Dave Okta"


class FakeResult:
    def __init__(self, *, row=None, rows=None, value=None, rowcount=1):
        self._row, self._rows, self._value, self.rowcount = row, rows or [], value, rowcount

    def one(self):
        assert self._row is not None, "one() called with no row configured"
        return self._row

    def one_or_none(self):
        return self._row

    def scalar(self):
        return self._value

    def scalar_one_or_none(self):
        return self._value

    def all(self):
        return self._rows


class FakeSession:
    """A minimal, STATEFUL double for studio_user / studio_role_assignment.

    Dispatches on SQL text like the other RBAC fakes, but — unlike them — mutates real table
    state rather than returning fixed rows, so a row provision_user_by_email creates in phase 1
    is the row resolve_principal's login upsert finds in phase 2.
    """

    def __init__(self):
        self.users = {}  # email -> {"user_id", "user_sub", "status", "display_name"}
        self.grants = []  # [{"user_id", "entity_id"}], all scoped to "skill" in this file
        self.sql = []

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)
        self.sql.append(sql)

        # provision_user_by_email — names an owner before they have ever signed in. No name to
        # write yet: the grant only carries an email, so display_name stays NULL until login.
        if "INSERT INTO studio_user" in sql and "SET email = excluded.email" in sql:
            email = bound["email"]
            row = self.users.setdefault(
                email,
                {"user_id": uuid.uuid4(), "user_sub": None, "status": "active", "display_name": None},
            )
            return FakeResult(row=(row["user_id"], row["status"], True))

        # provision_user — a real login. ON CONFLICT (email) is the repair path: it lands on
        # the row above and links user_sub, rather than creating a second identity. display_name
        # follows provision_user's own COALESCE: prefer a freshly supplied name, else keep what
        # was already on file (never overwrite a known value with NULL).
        if "INSERT INTO studio_user" in sql and "last_login_at" in sql:
            email = bound["email"]
            existing = self.users.get(email)
            created = existing is None
            row = existing or {
                "user_id": uuid.uuid4(),
                "user_sub": None,
                "status": "active",
                "display_name": None,
            }
            row["user_sub"] = row["user_sub"] or bound["user_sub"]
            row["display_name"] = bound.get("display_name") or row["display_name"]
            self.users[email] = row
            return FakeResult(row=(row["user_id"], row["status"], created))

        # resolve_principal's cheap path: find the caller by the sub their token carries.
        if "FROM studio_user" in sql and "user_sub" in sql:
            sub = bound.get("user_sub")
            match = next(
                ((email, row) for email, row in self.users.items() if row["user_sub"] == sub),
                None,
            )
            if match is None:
                return FakeResult(row=None)
            email, row = match
            return FakeResult(row=(row["user_id"], email, row["status"]))

        # grant_entity_owner's target-status check.
        if "studio_user.status" in sql:
            target = bound.get("user_id")
            row = next((r for r in self.users.values() if r["user_id"] == target), None)
            return FakeResult(value=row["status"] if row else None)

        # has_global_role — nobody in this scenario is a Super Admin.
        if "FROM studio_role_assignment" in sql and "entity_type IS NULL" in sql:
            return FakeResult(value=None)

        # active_owners_by_entity, at the top of _reconcile_skill_owners — the skill starts
        # this test with no owners on record.
        if "u.status" in sql:
            return FakeResult(rows=[])

        # grant_owner's write.
        if "INSERT INTO studio_role_assignment" in sql:
            self.grants.append(
                {"user_id": bound["user_id"], "entity_id": str(bound["entity_id"])}
            )
            return FakeResult(rowcount=1)

        # owned_entity_ids.
        if "FROM studio_role_assignment" in sql and "entity_type IS NOT NULL" in sql:
            target = bound.get("user_id")
            return FakeResult(
                rows=[("skill", g["entity_id"]) for g in self.grants if g["user_id"] == target]
            )

        # _live_entity_ids — the skill is still live.
        if "FROM skill" in sql:
            return FakeResult(rows=[(SKILL_ID,)])

        # GET /access's BTGAI-3248 policy-capability check (get_policy, once per
        # (resource, action) pair) — unseeded here, same as every (resource, action) this
        # test never configures. Not what this file is testing; only present so the call
        # doesn't 500.
        if "FROM studio_rbac_policy" in sql:
            return FakeResult(row=None)

        raise AssertionError(f"unexpected statement: {sql}")

    async def commit(self):
        pass

    async def rollback(self):
        pass


def make_client(session):
    app = FastAPI()
    app.include_router(rbac_routes.router)

    async def _get_test_db():
        return session

    app.dependency_overrides[get_db] = _get_test_db
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def clear_cache():
    rbac._user_cache.clear()
    yield
    rbac._user_cache.clear()


async def test_a_pre_provisioned_owner_sees_the_skill_on_their_first_real_login():
    """The full round trip the two RBAC test files never connect.

    1. Someone names dave@okta.com an owner of a skill he has never opened Studio to see — the
       exact path POST/PUT /api/skills' `owners` field takes through _reconcile_skill_owners.
       provision_user_by_email creates his studio_user row with `user_sub` NULL.
    2. Dave signs in for real. His token carries a `sub` (and a `name`) that the grant never
       recorded, so resolve_principal's user_sub lookup misses and falls to provision_user, which
       upserts on his email, links the sub to the SAME row rather than making him a second
       person, and fills in the display_name the email-only grant had no way to set.
    3. GET /api/rbac/access, authenticated as Dave, reports the skill in his ownership map.
    """
    session = FakeSession()

    await skill_routes._reconcile_skill_owners(
        session, SKILL_ID, [NEW_OWNER_EMAIL], granted_by=CALLER_ID
    )

    provisioned_user_id = session.users[NEW_OWNER_EMAIL]["user_id"]
    assert session.users[NEW_OWNER_EMAIL]["user_sub"] is None, "provisioned with no login yet"
    assert session.users[NEW_OWNER_EMAIL]["display_name"] is None, "no name to write yet"
    assert session.grants == [{"user_id": provisioned_user_id, "entity_id": str(SKILL_ID)}]

    claims = {"sub": NEW_OWNER_SUB, "email": NEW_OWNER_EMAIL, "name": NEW_OWNER_NAME}
    with patch.object(rbac, "_extract_claims", return_value=claims):
        resp = make_client(session).get(
            "/api/rbac/access", headers={"Authorization": "Bearer whatever"}
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["email"] == NEW_OWNER_EMAIL
    assert body["ownership"] == {"skill": [str(SKILL_ID)]}

    # The login landed on the SAME identity the grant created, not a second studio_user row.
    assert session.users[NEW_OWNER_EMAIL]["user_id"] == provisioned_user_id
    assert session.users[NEW_OWNER_EMAIL]["user_sub"] == NEW_OWNER_SUB
    # The name the token carried is now on file — filled in on login, not at grant time.
    assert session.users[NEW_OWNER_EMAIL]["display_name"] == NEW_OWNER_NAME
