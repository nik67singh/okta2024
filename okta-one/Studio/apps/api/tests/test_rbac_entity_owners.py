"""Tests for the co-ownership API — GET/POST/DELETE /api/rbac/entities/{type}/{id}/owners.

The DB is faked by dispatching on SQL text, following test_rbac_enforcement.py and
test_rbac_admin_routes.py: tests configure *state* rather than a call sequence, so they don't
bake an ordering into the fixture and then "verify" it. That matters more here than anywhere,
because the load-bearing assertion in this file is that the existence check happens BEFORE the
ownership check — a mock keyed on call order would assert its own setup.

A separate file from test_rbac_admin_routes.py rather than an extension of it: that FakeSession
is wired to global super_admin state (live_admins, target_status, search_rows) and these routes
ask entirely different questions of the database.

Two groups earn their keep more than the rest:

* **enforcement.** These routes hand out privilege, so they must block a non-owner
  unconditionally, including an anonymous caller's 401.
* **the last-owner floor.** Its point is that an entity can never become ownerless, and the
  interesting cases are the ones where the arithmetic is not simply "how many rows" — a
  deactivated co-owner does not count toward the floor, and revoking one is always allowed.

The raw SQL — FOR UPDATE OF ra, the ON CONFLICT inference against uq_sra_live_scoped, the
enum casts — is exercised against real Postgres by scripts/local/verify_rbac_local.py, not here.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import middleware.rbac as rbac
import rbac_routes
from database import get_db
from tests.sqlcapture import render

AUTH = {"Authorization": "Bearer test-token"}
CALLER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
TARGET_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
THIRD_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
CALLER_EMAIL = "owner@okta.com"
TARGET_EMAIL = "colleague@okta.com"
SUB = "00uOWNER"

SKILL_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
EVAL_ID = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"

OWNERS = f"/api/rbac/entities/skill/{SKILL_ID}/owners"


class FakeResult:
    def __init__(self, *, value=None, row=None, rows=None, rowcount=0):
        self._value, self._row, self._rows = value, row, rows or []
        self.rowcount = rowcount

    def scalar(self):
        return self._value

    def scalar_one_or_none(self):
        return self._value

    def one_or_none(self):
        return self._row

    def one(self):
        assert self._row is not None, "one() called with no row configured"
        return self._row

    def all(self):
        return self._rows


class FakeSession:
    """Dispatches on SQL text so tests configure state, not call order."""

    def __init__(
        self,
        *,
        identity=(CALLER_ID, CALLER_EMAIL, "active"),
        caller_is_admin=False,
        caller_is_owner=True,
        entity_exists=True,
        owner_rows=None,
        holders=None,
        target_status="active",
        target_exists=True,
        provisioned=(TARGET_ID, "active", False),
        already_granted=False,
        skill_status="active",
    ):
        self.identity = identity
        self.caller_is_admin = caller_is_admin
        self.caller_is_owner = caller_is_owner
        self.entity_exists = entity_exists
        # Rows list_entity_owners returns, as the driver would hand them back.
        self.owner_rows = owner_rows or []
        # Live owner grants as the FOR UPDATE lock would return them: (user_id, user status).
        self.holders = holders if holders is not None else [(CALLER_ID, "active")]
        self.target_status = target_status
        self.target_exists = target_exists
        self.provisioned = provisioned
        self.already_granted = already_granted
        self.skill_status = skill_status

        self.grants, self.revokes, self.sql = [], [], []
        # skill_audit_log rows staged with session.add (BTGAI-3870).
        self.added = []
        self.list_role_binds = []
        self.committed = self.rolled_back = 0

    async def execute(self, stmt, params=None):
        sql, params = render(stmt, params)
        self.sql.append(sql)

        if "INSERT INTO studio_user" in sql:
            return FakeResult(row=self.provisioned)
        if "INSERT INTO studio_role_assignment" in sql:
            self.grants.append(params)
            return FakeResult(rowcount=0 if self.already_granted else 1)
        if "UPDATE studio_role_assignment" in sql:
            self.revokes.append(params)
            return FakeResult(rowcount=1)
        # Before the generic studio_role_assignment branches: the revoke lock also filters on
        # the `owner` role, so it has to be claimed by the more specific test first.
        if "FOR UPDATE OF ra" in sql:
            return FakeResult(rows=list(self.holders))
        if "granted_by_email" in sql:
            self.list_role_binds.append(params.get("role"))
            return FakeResult(rows=self.owner_rows)
        if "FROM studio_role_assignment" in sql and "entity_type IS NULL" in sql:
            return FakeResult(value=1 if self.caller_is_admin else None)
        # The role is a bound parameter now, not a literal in the SQL, so this reads the bind.
        if "FROM studio_role_assignment" in sql and params.get("role") == "owner":
            return FakeResult(value=1 if self.caller_is_owner else None)
        # The deactivated-skill guard reads the status; the existence check reads the id.
        if "SELECT skill.status" in sql:
            return FakeResult(value=self.skill_status if self.entity_exists else None)
        if "FROM skill" in sql:
            return FakeResult(value=1 if self.entity_exists else None)
        # Identity resolution keys on user_sub; the grant's status check keys on user_id.
        if "FROM studio_user" in sql and "user_sub" in sql:
            return FakeResult(row=self.identity)
        # The revoke audit row names the revoked owner by email.
        if "SELECT studio_user.email" in sql:
            return FakeResult(value=TARGET_EMAIL)
        if "FROM studio_user" in sql and "status" in sql:
            return FakeResult(value=self.target_status)
        if "FROM studio_user" in sql:
            return FakeResult(value=TARGET_ID if self.target_exists else None)
        raise AssertionError(f"unexpected SQL: {sql[:180]}")

    def add(self, row):
        self.added.append(row)

    async def commit(self):
        self.committed += 1

    async def rollback(self):
        self.rolled_back += 1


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


def claims(sub=SUB, email=CALLER_EMAIL):
    return {"sub": sub, "email": email}


def owner_row(user_id=CALLER_ID, email=CALLER_EMAIL, **kw):
    return SimpleNamespace(
        user_id=user_id,
        email=email,
        display_name=kw.get("display_name", "An Owner"),
        status=kw.get("status", "active"),
        granted_at=kw.get("granted_at"),
        granted_by_email=kw.get("granted_by_email", "creator@okta.com"),
    )


# Every route under test, with a body where one is required. Parametrised over rather than
# spot-checked: a guard is only as good as its weakest route, and the whole point of a single
# shared `_entity_owner_only` instance is that all three answer identically.
ROUTES = [
    ("get", OWNERS, {}),
    ("post", OWNERS, {"json": {"email": TARGET_EMAIL}}),
    ("delete", f"{OWNERS}/{TARGET_ID}", {}),
]
ROUTE_IDS = ["list", "grant", "revoke"]


# ── enforcement: these routes hand out privilege ─────────────────────────────


@pytest.mark.parametrize("method,path,kwargs", ROUTES, ids=ROUTE_IDS)
def test_these_routes_are_closed_to_a_non_owner(method, path, kwargs):
    """A non-owner must never reach these — any authenticated user POSTing themselves onto
    any Expert Agent in the system would be a completed privilege escalation.
    """
    session = FakeSession(caller_is_owner=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = getattr(make_client(session), method)(path, **kwargs)

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"
    assert session.grants == [] and session.revokes == []


@pytest.mark.parametrize("method,path,kwargs", ROUTES, ids=ROUTE_IDS)
def test_these_routes_are_closed_to_an_anonymous_caller(method, path, kwargs):
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = getattr(make_client(session), method)(path, **kwargs)

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "NOT_AUTHENTICATED"
    assert session.grants == [] and session.revokes == []


@pytest.mark.parametrize("method,path,kwargs", ROUTES, ids=ROUTE_IDS)
def test_these_routes_are_closed_to_a_deactivated_caller(method, path, kwargs):
    session = FakeSession(identity=(CALLER_ID, CALLER_EMAIL, "deactivated"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = getattr(make_client(session), method)(path, **kwargs)

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "USER_DEACTIVATED"


def test_the_owner_routes_are_registered_at_their_expected_paths():
    paths = {
        r.path
        for r in rbac_routes.router.routes
        if "owners" in getattr(r, "path", "")
    }
    assert paths == {
        "/api/rbac/entities/{entity_type}/{entity_id}/owners",
        "/api/rbac/entities/{entity_type}/{entity_id}/owners/{user_id}",
    }


# ── the decision order (§5.3) ────────────────────────────────────────────────


@pytest.mark.parametrize("method,path,kwargs", ROUTES, ids=ROUTE_IDS)
def test_404_before_403_for_an_entity_that_does_not_exist(method, path, kwargs):
    """A non-owner asking about a missing skill gets 404, not 403.

    The order is the security property: answering 403 would confirm the id is real to someone
    with no access to it, which is an enumeration oracle.
    """
    session = FakeSession(entity_exists=False, caller_is_owner=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = getattr(make_client(session), method)(path, **kwargs)

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NOT_FOUND"
    # The ownership question was never asked — that is what "before" means here.
    assert not any("role = 'owner'" in s and "LIMIT 1" in s for s in session.sql)


@pytest.mark.parametrize("method,path,kwargs", ROUTES, ids=ROUTE_IDS)
def test_a_super_admin_bypasses_ownership(method, path, kwargs):
    # Holders are set so the revoke route's own policy is satisfied; what's under test is the
    # guard letting a caller with no owner row reach the handler at all.
    session = FakeSession(
        caller_is_admin=True,
        caller_is_owner=False,
        holders=[(CALLER_ID, "active"), (TARGET_ID, "active")],
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = getattr(make_client(session), method)(path, **kwargs)

    assert resp.status_code == 200
    # Step 2 short-circuits the GUARD: it never asks whether the caller owns the entity.
    # (POST then makes its own existence check, which is why that is not asserted here — see
    # test_a_super_admin_cannot_grant_ownership_of_a_nonexistent_entity.)
    assert not any("role = 'owner'" in s and "LIMIT 1" in s for s in session.sql)


def test_a_non_uuid_entity_id_is_404_not_500():
    """CAST('garbage' AS uuid) raises in Postgres; entity_exists must catch it first."""
    session = FakeSession(caller_is_owner=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/rbac/entities/skill/not-a-uuid/owners")

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NOT_FOUND"


# ── entity_type validation ───────────────────────────────────────────────────


def test_an_eval_is_refused_and_says_why():
    """Evals hold no owner rows — permission derives from the Expert Agents they cover.

    Granting one would write a row require_eval_owner never reads, i.e. an ownership record that
    silently does nothing. The message has to point at the skills instead, or the caller just
    retries with a different id.
    """
    session = FakeSession(caller_is_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get(f"/api/rbac/entities/eval/{EVAL_ID}/owners")

    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["code"] == "UNSUPPORTED_ENTITY_TYPE"
    assert "Coworker Skills" in detail["message"]


def test_an_unregistered_entity_type_is_400_not_500():
    """entity_exists raises NotImplementedError for an unregistered type.

    The guard has to reject the type before reaching it — routing this through _deny instead
    would let the NotImplementedError surface as a 500.
    """
    session = FakeSession(caller_is_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get(f"/api/rbac/entities/widget/{SKILL_ID}/owners")

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_ENTITY_TYPE"


def test_unsupported_type_is_refused_after_authentication():
    """§5.3 puts 401 ahead of every other answer, including request-shape complaints."""
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).get(f"/api/rbac/entities/widget/{SKILL_ID}/owners")

    assert resp.status_code == 401


def test_supported_types_track_the_existence_registry():
    """owner_managed_entity_types must not become a second, drifting list."""
    # The registry holds statement builders; only its keys matter here.
    with patch.dict(rbac._ENTITY_EXISTS, {"widget": lambda entity_id: None}, clear=False):
        assert "widget" in rbac.owner_managed_entity_types()
    assert "widget" not in rbac.owner_managed_entity_types()
    assert rbac.owner_managed_entity_types() == frozenset(rbac._ENTITY_EXISTS)
    assert "eval" not in rbac.owner_managed_entity_types()


# ── GET: the owner table ─────────────────────────────────────────────────────


def test_lists_owners_with_self_flagged():
    session = FakeSession(
        owner_rows=[owner_row(), owner_row(user_id=TARGET_ID, email=TARGET_EMAIL)]
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get(OWNERS)

    assert resp.status_code == 200
    body = resp.json()
    assert [o["email"] for o in body] == [CALLER_EMAIL, TARGET_EMAIL]
    assert [o["isSelf"] for o in body] == [True, False]
    assert body[0]["grantedByEmail"] == "creator@okta.com"


def test_lists_a_deactivated_owner_rather_than_hiding_them():
    """They still hold the grant. A row you cannot see but can still DELETE is worse."""
    session = FakeSession(
        owner_rows=[owner_row(user_id=TARGET_ID, email=TARGET_EMAIL, status="deactivated")]
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get(OWNERS)

    assert resp.status_code == 200
    assert resp.json()[0]["status"] == "deactivated"


def test_tolerates_a_missing_grantor():
    """granted_by is NOT NULL, but a runbook-seeded row can point at a since-removed user."""
    session = FakeSession(owner_rows=[owner_row(granted_by_email=None, granted_at=None)])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get(OWNERS)

    assert resp.status_code == 200
    assert resp.json()[0]["grantedByEmail"] is None
    assert resp.json()[0]["grantedAt"] is None


def test_a_super_admin_gets_no_synthetic_row_for_themselves():
    """Real grants only — the same honesty rule /access follows for `ownership`.

    Inventing a row would make the table disagree with what DELETE can act on.
    """
    session = FakeSession(
        caller_is_admin=True,
        caller_is_owner=False,
        owner_rows=[owner_row(user_id=TARGET_ID, email=TARGET_EMAIL)],
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get(OWNERS)

    assert [o["email"] for o in resp.json()] == [TARGET_EMAIL]


# ── POST: adding a co-owner ──────────────────────────────────────────────────


def test_grants_ownership_to_a_colleague():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    assert resp.status_code == 200
    assert resp.json() == {
        "userId": str(TARGET_ID),
        "email": TARGET_EMAIL,
        "granted": True,
        "userCreated": False,
    }
    assert session.committed == 1

    grant = session.grants[0]
    # Typed columns, so the binds are UUID objects rather than the strings the hand-written
    # casts took.
    assert grant["user_id"] == TARGET_ID
    assert grant["entity_type"] == "skill"
    assert str(grant["entity_id"]) == SKILL_ID
    # Attributed to the GRANTER, not the recipient — the audit trail's whole purpose here.
    # grant_owner's create-path default would have written the target's own id.
    assert grant["granted_by"] == CALLER_ID

    [row] = session.added
    assert row.action == "entity_owner.grant"
    assert str(row.skill_id) == SKILL_ID
    assert row.changes == {"owners": {"added": [TARGET_EMAIL], "removed": []}}


def test_a_super_admin_cannot_grant_ownership_of_a_nonexistent_entity():
    """Their §5.3 step-2 bypass skipped the existence check, and this handler writes.

    A grant naming an id that exists nowhere is inert — _live_entity_ids filters it out of every
    inventory — but it is also unrevokable-by-UI junk in the audit table.
    """
    session = FakeSession(caller_is_admin=True, caller_is_owner=False, entity_exists=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NOT_FOUND"
    assert session.grants == [] and session.committed == 0


def test_an_owner_grant_does_not_re_check_existence():
    """The guard already did it for a non-admin; a second query per grant would be waste."""
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    assert resp.status_code == 200
    # The deactivated-skill guard's status read is a different question, not a repeat.
    existence = [s for s in session.sql if "FROM skill" in s and "SELECT skill.status" not in s]
    assert len(existence) == 1


def test_regranting_an_existing_owner_is_idempotent():
    session = FakeSession(already_granted=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    assert resp.status_code == 200
    assert resp.json()["granted"] is False
    # Nothing changed, so there is nothing to put in the skill audit log.
    assert session.added == []


def test_grants_to_someone_who_has_never_opened_studio():
    """Takes an email, not a user_id, precisely so this works — their row is created here."""
    session = FakeSession(provisioned=(TARGET_ID, "active", True))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    assert resp.status_code == 200
    assert resp.json()["userCreated"] is True


def test_normalises_the_target_email():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": "  Colleague@Okta.com "})

    assert resp.status_code == 200
    assert resp.json()["email"] == TARGET_EMAIL


def test_rejects_a_non_email():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": "not-an-email"})

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "INVALID_EMAIL"
    assert session.grants == []


def test_refuses_a_deactivated_target_and_rolls_back_the_provisioning():
    """The grant would never take effect — resolve_principal raises for them regardless.

    The rollback matters as much as the refusal: committing the bare identity row would leave a
    studio_user with no purpose behind every rejected grant.
    """
    session = FakeSession(target_status="deactivated")
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "TARGET_DEACTIVATED"
    assert session.grants == []
    assert session.rolled_back == 1 and session.committed == 0


# ── DELETE: removing a co-owner ──────────────────────────────────────────────


def test_revokes_a_co_owner():
    session = FakeSession(holders=[(CALLER_ID, "active"), (TARGET_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{TARGET_ID}")

    assert resp.status_code == 200
    assert resp.json() == {"userId": str(TARGET_ID), "revoked": True}
    assert session.committed == 1

    revoke = session.revokes[0]
    # `target` was the hand-written statement's own bind name; the UPDATE now names the column.
    assert revoke["user_id"] == TARGET_ID
    assert revoke["entity_type"] == "skill"
    assert str(revoke["entity_id"]) == SKILL_ID
    assert revoke["revoked_by"] == CALLER_ID

    [row] = session.added
    assert row.action == "entity_owner.revoke"
    assert str(row.skill_id) == SKILL_ID
    assert row.changes == {"owners": {"added": [], "removed": [TARGET_EMAIL]}}


def test_revoke_is_soft():
    """The row stays, with revoked_at / revoked_by set — history, not a delete."""
    session = FakeSession(holders=[(CALLER_ID, "active"), (TARGET_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        make_client(session).delete(f"{OWNERS}/{TARGET_ID}")

    update = next(s for s in session.sql if s.startswith("UPDATE studio_role_assignment"))
    assert "SET revoked_at=now()" in update
    assert "DELETE" not in update


def test_an_owner_may_renounce_their_own_ownership():
    """Unlike a global Super Admin demotion, this strands nothing — a co-owner can add you back."""
    session = FakeSession(holders=[(CALLER_ID, "active"), (TARGET_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{CALLER_ID}")

    assert resp.status_code == 200
    assert session.revokes[0]["user_id"] == CALLER_ID


def test_refuses_to_remove_the_last_owner():
    session = FakeSession(holders=[(TARGET_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{TARGET_ID}")

    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "LAST_OWNER"
    assert session.revokes == []


def test_refuses_a_self_renounce_that_would_leave_nobody():
    """The floor catches the self case too — it is not a separate policy that could be skipped."""
    session = FakeSession(holders=[(CALLER_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{CALLER_ID}")

    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "LAST_OWNER"


def test_a_deactivated_co_owner_does_not_satisfy_the_floor():
    """The divergence from revoke_super_admin, which counts grants regardless of holder status.

    Two live grants here, but only one holder who can act. Counting the deactivated one would
    let the entity be left effectively ownerless while the guard reported success.
    """
    session = FakeSession(holders=[(CALLER_ID, "active"), (TARGET_ID, "deactivated")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{CALLER_ID}")

    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "LAST_OWNER"


def test_a_deactivated_owner_can_always_be_revoked():
    """The corollary: removing them cannot lower the active count, so the floor does not apply.

    Without this, a sole active owner could never clean up a departed colleague's grant.
    """
    session = FakeSession(holders=[(CALLER_ID, "active"), (TARGET_ID, "deactivated")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{TARGET_ID}")

    assert resp.status_code == 200
    assert session.revokes[0]["user_id"] == TARGET_ID


def test_revoking_a_non_owner_is_404():
    session = FakeSession(holders=[(CALLER_ID, "active"), (THIRD_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{TARGET_ID}")

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NOT_AN_OWNER"
    assert session.revokes == []


def test_revoking_an_unknown_user_is_distinguished_from_a_non_owner():
    """A UI showing a stale owner list needs to tell 'gone' from 'never owned this' apart."""
    session = FakeSession(
        holders=[(CALLER_ID, "active"), (THIRD_ID, "active")], target_exists=False
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{TARGET_ID}")

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NO_SUCH_USER"


def test_a_non_uuid_user_id_is_404_not_500():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/not-a-uuid")

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NO_SUCH_USER"
    assert session.revokes == []


def test_the_holder_read_takes_the_row_lock():
    """A plain count-then-update lets two concurrent revokes both pass the floor.

    Under READ COMMITTED each would see 2 owners, each conclude it is not the last, and both
    commit — leaving the entity ownerless, the exact outcome the floor exists to prevent. Scoped
    to `ra` so co-owner management does not contend with provision_user's upsert on every login.
    """
    session = FakeSession(holders=[(CALLER_ID, "active"), (TARGET_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        make_client(session).delete(f"{OWNERS}/{TARGET_ID}")

    # The skill-row lock (see the deactivated-skill guard) is a different FOR UPDATE; this test
    # is about the grant-holder read.
    lock = next(s for s in session.sql if "FOR UPDATE OF ra" in s)
    assert "JOIN studio_user AS u" in lock


# ── role=skill_sme — the generalized grant/revoke/list, one role down from owner ──
#
# skill_sme reuses every route above via an optional `role` query/body param (default
# "owner", so every test above exercises the unchanged default path). These tests pin the
# two ways skill_sme genuinely diverges from owner: (1) it is refused outright for any
# entity_type other than "skill", and (2) it has NO "last holder" floor — see
# revoke_entity_owner's docstring for why that asymmetry is intentional, not a gap.


def test_validate_entity_role_rejects_skill_sme_for_a_non_skill_entity_type():
    """skill_sme only exists to gate Feedback reads on skills — a tool/collection SME grant
    would invent a concept nothing reads.

    Exercised directly rather than through HTTP: `owner_managed_entity_types()` today lists
    only "skill" (see _ENTITY_EXISTS), so `require_entity_owner` itself already 400s any
    other entity_type before a handler runs — _validate_entity_role's own check is
    unreachable through the live routes today, but is defense-in-depth for the day a second
    type (e.g. tool) is registered without anyone remembering skill_sme is skill-only.
    """
    with pytest.raises(HTTPException) as exc_info:
        rbac_routes._validate_entity_role("tool", "skill_sme")

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["code"] == "INVALID_ROLE"


def test_validate_entity_role_allows_skill_sme_for_skill():
    rbac_routes._validate_entity_role("skill", "skill_sme")  # does not raise


def test_validate_entity_role_allows_owner_for_any_type():
    rbac_routes._validate_entity_role("tool", "owner")  # does not raise
    rbac_routes._validate_entity_role("skill", "owner")  # does not raise


def test_grants_skill_sme_to_a_colleague():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            OWNERS, json={"email": TARGET_EMAIL, "role": "skill_sme"}
        )

    assert resp.status_code == 200
    assert resp.json()["granted"] is True
    assert session.grants[0]["role"] == "skill_sme"
    # SMEs are logged under their own key so they are not mistaken for owners.
    assert session.added[0].changes == {"smes": {"added": [TARGET_EMAIL], "removed": []}}


def test_lists_skill_smes_separately_from_owners():
    """`role=skill_sme` on GET must bind that role into the query, not silently list owners."""
    session = FakeSession(owner_rows=[owner_row(email="sme@okta.com")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get(f"{OWNERS}?role=skill_sme")

    assert resp.status_code == 200
    assert resp.json()[0]["email"] == "sme@okta.com"
    assert session.list_role_binds == ["skill_sme"]


def test_lists_owners_by_default_without_a_role_param():
    session = FakeSession(owner_rows=[owner_row()])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get(OWNERS)

    assert resp.status_code == 200
    assert session.list_role_binds == ["owner"]


def test_revokes_a_skill_sme_grant():
    session = FakeSession(holders=[(CALLER_ID, "active"), (TARGET_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{TARGET_ID}?role=skill_sme")

    assert resp.status_code == 200
    assert session.revokes[0]["role"] == "skill_sme"


def test_revoking_the_only_skill_sme_is_allowed_unlike_owner():
    """The core divergence from role=owner: no LAST_OWNER-style floor for skill_sme."""
    session = FakeSession(holders=[(TARGET_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{TARGET_ID}?role=skill_sme")

    assert resp.status_code == 200
    assert session.revokes[0]["role"] == "skill_sme"


def test_revoking_the_only_skill_sme_via_self_renounce_is_also_allowed():
    session = FakeSession(holders=[(CALLER_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{CALLER_ID}?role=skill_sme")

    assert resp.status_code == 200


def test_a_skill_sme_grant_and_an_owner_grant_on_the_same_entity_are_independent():
    """Granting skill_sme to someone must never look like — or collide with — an owner
    grant for the same (user, entity); the unique index is keyed on role too."""
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        owner_resp = make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})
        sme_resp = make_client(session).post(
            OWNERS, json={"email": TARGET_EMAIL, "role": "skill_sme"}
        )

    assert owner_resp.status_code == 200 and sme_resp.status_code == 200
    assert owner_resp.json()["granted"] is True
    assert sme_resp.json()["granted"] is True
    assert [g["role"] for g in session.grants] == ["owner", "skill_sme"]


def test_a_non_skill_entity_type_is_still_400_with_role_skill_sme():
    """`tool` isn't in owner_managed_entity_types() at all today (see _ENTITY_EXISTS), so
    `_entity_owner_only` refuses it before the handler's own _validate_entity_role ever
    runs — the request still 400s, just for that reason (UNSUPPORTED_ENTITY_TYPE) rather
    than INVALID_ROLE. Once/if a second entity type is ever registered, that's the moment
    _validate_entity_role's own check (pinned directly above, unit-style) starts mattering
    through the live routes too."""
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(
            f"/api/rbac/entities/tool/some-tool-id/owners/{TARGET_ID}?role=skill_sme"
        )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_ENTITY_TYPE"
    assert session.revokes == []


# ── audit events for ownership changes ───────────────────────────────────────


def test_owner_grant_emits_an_audit_event():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()), \
         patch.object(rbac_routes, "audit") as audit_mock:
        make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args == ("entity_owner.grant", CALLER_EMAIL)
    assert kwargs["target_type"] == "skill"
    assert kwargs["target_id"] == SKILL_ID
    assert kwargs["grantee_email"] == TARGET_EMAIL
    assert kwargs["role"] == "owner"
    assert kwargs["rbac_audit"] is True


def test_owner_revoke_emits_an_audit_event():
    session = FakeSession(holders=[(CALLER_ID, "active"), (TARGET_ID, "active")])
    with patch.object(rbac, "_extract_claims", return_value=claims()), \
         patch.object(rbac_routes, "audit") as audit_mock:
        make_client(session).delete(f"{OWNERS}/{TARGET_ID}")

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args == ("entity_owner.revoke", CALLER_EMAIL)
    assert kwargs["target_id"] == SKILL_ID
    assert kwargs["grantee_user_id"] == str(TARGET_ID)
    assert kwargs["rbac_audit"] is True


# ── Deactivated Expert Agents (BTGAI-3776) ──────────────────────────────────


@pytest.mark.parametrize("status", ["deactivated", " Deactivated "])
def test_grant_on_a_deactivated_skill_is_refused(status):
    session = FakeSession(skill_status=status)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "SKILL_DEACTIVATED"
    assert session.grants == []
    assert session.committed == 0


def test_revoke_on_a_deactivated_skill_is_refused():
    session = FakeSession(
        skill_status="deactivated",
        holders=[(CALLER_ID, "active"), (TARGET_ID, "active")],
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"{OWNERS}/{TARGET_ID}")

    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "SKILL_DEACTIVATED"
    assert session.revokes == []


def test_a_super_admin_cannot_change_owners_of_a_deactivated_skill():
    session = FakeSession(caller_is_admin=True, skill_status="deactivated")
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    assert resp.status_code == 409
    assert session.grants == []


def test_the_deactivated_guard_locks_the_skill_row_through_the_ownership_change():
    """The status read and the grant/revoke must not be separable by a concurrent deactivation.

    Without FOR UPDATE an owner change can read "active", then commit after the skill is retired
    or replaced, altering a frozen audit record or missing the owner carry-over.
    """
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        make_client(session).post(OWNERS, json={"email": TARGET_EMAIL})

    status_read = next(s for s in session.sql if "SELECT skill.status" in s)
    assert status_read.rstrip().endswith("FOR UPDATE")
    # It is taken before the grant is written, so the lock covers the write.
    first_write = next(
        i for i, s in enumerate(session.sql) if "INSERT INTO studio_role_assignment" in s
    )
    assert session.sql.index(status_read) < first_write
