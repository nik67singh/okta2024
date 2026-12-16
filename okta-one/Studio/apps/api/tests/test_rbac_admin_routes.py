"""Tests for the Super Admin management API (rbac_routes.py).

The DB is faked by dispatching on SQL text, following test_rbac_enforcement.py: tests configure
*state* rather than a call sequence, so they don't bake an ordering into the fixture and then
"verify" it.

The single most important group here is `enforcement`. These routes hand out privilege, so
they must block a non-admin unconditionally, including an anonymous caller's 401.

The raw SQL — FOR UPDATE, the ON CONFLICT inference, the ILIKE ESCAPE — is exercised against
real Postgres by scripts/local/verify_rbac_local.py, not here.
"""

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import middleware.rbac as rbac
import rbac_routes
from database import get_db
from enums import StudioEntityType
from tests.sqlcapture import render

AUTH = {"Authorization": "Bearer test-token"}
CALLER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
TARGET_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
CALLER_EMAIL = "admin@okta.com"
TARGET_EMAIL = "newadmin@okta.com"
SUB = "00uADMIN"

# Entities for the /access ownership inventory. Strings, not UUID objects: they stand in for what
# the driver hands back, and the payload has to serialise them either way.
SKILL_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
SKILL_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
TOOL_ID = "cccccccc-cccc-cccc-cccc-cccccccccccc"
EVAL_1 = "eeee0001-eeee-eeee-eeee-eeeeeeeeeeee"
EVAL_2 = "eeee0002-eeee-eeee-eeee-eeeeeeeeeeee"
EVAL_3 = "eeee0003-eeee-eeee-eeee-eeeeeeeeeeee"


class _Scalars:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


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

    def scalars(self):
        return _Scalars(self._rows)


class FakeSession:
    """Dispatches on SQL text so tests configure state, not call order."""

    def __init__(
        self,
        *,
        identity=(CALLER_ID, CALLER_EMAIL, "active"),
        caller_is_admin=True,
        caller_is_reviewer=False,
        live_admins=None,
        target_status="active",
        target_exists=True,
        provisioned=(TARGET_ID, "active", False),
        already_granted=False,
        admin_rows=None,
        search_rows=None,
        owner_grants=None,
        live_skill_ids=None,
        eval_rows=None,
        policy_row=None,
        policy_rows_by_key=None,
        active_assumption=None,
        sme_skill_names=None,
    ):
        self.identity = identity
        self.caller_is_admin = caller_is_admin
        self.caller_is_reviewer = caller_is_reviewer
        # (assumed_role, created_at, expires_at) or None — resolve_principal's
        # _active_assumption() lookup, run for every super-admin caller now that
        # assume_role_enabled() is unconditional. None means "not currently simulating any
        # role", which is what every test not explicitly about assumption needs.
        self.active_assumption = active_assumption
        # Live global super_admin user_ids, as the FOR UPDATE lock would return them.
        self.live_admins = live_admins if live_admins is not None else [CALLER_ID, TARGET_ID]
        self.target_status = target_status
        self.target_exists = target_exists
        self.provisioned = provisioned
        self.already_granted = already_granted
        self.admin_rows = admin_rows or []
        self.search_rows = search_rows or []
        # Live scoped `owner` grants, as (entity_type, entity_id) pairs.
        self.owner_grants = owner_grants or []
        # Which granted skill ids still exist. None means "all of them" — the liveness filter is
        # only interesting to a test that is deliberately leaving a grant dangling.
        self.live_skill_ids = live_skill_ids
        self.eval_rows = eval_rows or []
        # The pre-write studio_rbac_policy row put_rbac_policy reads for its audit `before`
        # diff — None models an unseeded (resource, action), same convention as get_policy.
        self.policy_row = policy_row
        # GET /access's per-(resource, action) policy-capability check (BTGAI-3248): a dict
        # keyed "<resource>:<action>" (e.g. "chat:use") -> SimpleNamespace(min_role=...,
        # filter_by_owner=...), or None/missing to model an unseeded pair. Independent of
        # `policy_row` above, which only ever answers for the single (resource, action) a
        # PUT-policy test is targeting.
        self.policy_rows_by_key = policy_rows_by_key or {}
        # Live skills the caller holds a `skill_sme` grant on, by name — what
        # qualifying_skill_names_by_email returns when asked about min_role="skill_sme".
        self.sme_skill_names = sme_skill_names or []

        self.grants, self.revokes, self.sql = [], [], []
        self.policy_writes = []
        self.committed = self.rolled_back = 0

    async def execute(self, stmt, params=None):
        sql, params = render(stmt, params)
        self.sql.append(sql)

        if "FROM studio_role_assumption" in sql:
            return FakeResult(row=self.active_assumption)
        if "INSERT INTO studio_role_assumption" in sql:
            return FakeResult()
        if "INSERT INTO studio_rbac_policy" in sql:
            self.policy_writes.append(params)
            return FakeResult(rowcount=1)
        if "FROM studio_rbac_policy" in sql:
            # GET /access's per-key lookups take priority when configured, so a test can
            # exercise both endpoints' get_policy() calls in the same FakeSession without
            # one shape masking the other; PUT-policy tests never set policy_rows_by_key,
            # so they fall through to the single `policy_row` unconditionally as before.
            if self.policy_rows_by_key:
                resource = params.get("resource")
                action = params.get("action")
                key = f"{getattr(resource, 'value', resource)}:{getattr(action, 'value', action)}"
                return FakeResult(row=self.policy_rows_by_key.get(key))
            return FakeResult(row=self.policy_row)
        if "INSERT INTO studio_user" in sql:
            return FakeResult(row=self.provisioned)
        if "UPDATE studio_user" in sql:
            return FakeResult(rowcount=1)
        if "INSERT INTO studio_role_assignment" in sql:
            self.grants.append(params)
            return FakeResult(rowcount=0 if self.already_granted else 1)
        if "UPDATE studio_role_assignment" in sql:
            self.revokes.append(params)
            return FakeResult(rowcount=1)
        # Before the generic studio_role_assignment branch: the revoke lock and has_global_role
        # both filter on `entity_type IS NULL`.
        if "FOR UPDATE" in sql:
            return FakeResult(rows=list(self.live_admins))
        if "granted_by_email" in sql:
            return FakeResult(rows=self.admin_rows)
        if "ILIKE" in sql:
            return FakeResult(rows=self.search_rows)
        # Before the entity_type-IS-NULL branch below. The two don't actually collide — that
        # branch tests for the substring "entity_type IS NULL", which "IS NOT NULL" does not
        # contain — but ordering it here means a reworded predicate can't silently reroute the
        # ownership inventory into the has_global_role answer.
        if "FROM studio_role_assignment" in sql and "entity_type IS NOT NULL" in sql:
            return FakeResult(rows=list(self.owner_grants))
        if "FROM studio_role_assignment" in sql and "entity_type IS NULL" in sql:
            role = params.get("role")
            has_role = self.caller_is_reviewer if role == "reviewer" else self.caller_is_admin
            return FakeResult(value=1 if has_role else None)
        if "FROM studio_role_assignment" in sql:
            roles = params.get("role") or []
            if isinstance(roles, str):
                roles = [roles]
            has_owner = "owner" in roles and bool(self.owner_grants)
            return FakeResult(value=1 if has_owner else None)
        if "FROM skill JOIN studio_role_assignment" in sql and "skill_sme" in (
            params.get("role") or []
        ):
            return FakeResult(rows=[(name,) for name in self.sme_skill_names])
        if "FROM skill" in sql:
            live = (
                [eid for etype, eid in self.owner_grants if etype == "skill"]
                if self.live_skill_ids is None
                else self.live_skill_ids
            )
            return FakeResult(rows=[(sid,) for sid in live])
        if "FROM eval_jobs" in sql:
            return FakeResult(rows=[(eid,) for eid in self.eval_rows])
        # Identity resolution keys on user_sub; the grant's status check keys on user_id.
        if "FROM studio_user" in sql and "user_sub" in sql:
            return FakeResult(row=self.identity)
        if "FROM studio_user" in sql and "status" in sql:
            return FakeResult(value=self.target_status)
        if "FROM studio_user" in sql:
            return FakeResult(value=TARGET_ID if self.target_exists else None)
        raise AssertionError(f"unexpected SQL: {sql[:180]}")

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


def make_assumption_client(session, principal):
    app = FastAPI()
    app.include_router(rbac_routes.router)

    async def _get_test_db():
        return session

    app.dependency_overrides[get_db] = _get_test_db
    app.dependency_overrides[rbac_routes._assumption_actor_only] = lambda: principal
    return TestClient(app, raise_server_exceptions=False)


def make_reviewer_client(session, principal=None):
    app = FastAPI()
    app.include_router(rbac_routes.router)

    async def _get_test_db():
        return session

    principal = principal or rbac.Principal(
        user_id=CALLER_ID,
        email=CALLER_EMAIL,
        is_super_admin=False,
        groups=[],
    )
    app.dependency_overrides[get_db] = _get_test_db
    app.dependency_overrides[rbac_routes._reviewer_manager] = lambda: principal
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def clear_cache():
    rbac._user_cache.clear()
    yield
    rbac._user_cache.clear()


def claims(sub=SUB, email=CALLER_EMAIL):
    return {"sub": sub, "email": email}


def admin_row(user_id=CALLER_ID, email=CALLER_EMAIL, **kw):
    return SimpleNamespace(
        user_id=user_id,
        email=email,
        display_name=kw.get("display_name", "An Admin"),
        status=kw.get("status", "active"),
        granted_at=kw.get("granted_at"),
        granted_by_email=kw.get("granted_by_email", "platform@okta.com"),
    )


def reviewer_row(user_id=TARGET_ID, email=TARGET_EMAIL, **kw):
    return SimpleNamespace(
        user_id=user_id,
        email=email,
        display_name=kw.get("display_name", "A Reviewer"),
        status=kw.get("status", "active"),
        granted_at=kw.get("granted_at"),
        granted_by=kw.get("granted_by", CALLER_ID),
        granted_by_email=kw.get("granted_by_email", CALLER_EMAIL),
    )


def test_list_reviewers_returns_global_reviewer_grants():
    session = FakeSession()
    granted_at = datetime(2026, 10, 13, 12, 0, tzinfo=timezone.utc)
    with patch.object(
        rbac_routes,
        "list_reviewers",
        new=AsyncMock(
            return_value=[reviewer_row(granted_at=granted_at, display_name="Review User")]
        ),
    ):
        response = make_reviewer_client(session).get("/api/rbac/reviewers")

    assert response.status_code == 200
    assert response.json() == [
        {
            "userId": str(TARGET_ID),
            "email": TARGET_EMAIL,
            "displayName": "Review User",
            "status": "active",
            "grantedAt": granted_at.isoformat(),
            "grantedByEmail": CALLER_EMAIL,
            "isSelf": False,
            "canRemove": True,
        }
    ]


@pytest.mark.parametrize("granted", [True, False])
def test_add_reviewer_verifies_employee_and_reports_duplicate_grants(granted):
    session = FakeSession()
    with (
        patch.object(
            rbac_routes,
            "_lookup_okta_employee",
            new=AsyncMock(return_value="Review User"),
        ) as lookup,
        patch.object(
            rbac_routes,
            "provision_user_by_email",
            new=AsyncMock(return_value=(TARGET_ID, "active", False)),
        ),
        patch.object(
            rbac_routes,
            "grant_reviewer",
            new=AsyncMock(return_value=granted),
        ) as grant,
    ):
        response = make_reviewer_client(session).post(
            "/api/rbac/reviewers", json={"emails": [f"  {TARGET_EMAIL.upper()}  "]}
        )

    assert response.status_code == 200
    assert response.json()["reviewers"][0]["granted"] is granted
    assert response.json()["reviewers"][0]["email"] == TARGET_EMAIL
    lookup.assert_awaited_once_with(TARGET_EMAIL)
    grant.assert_awaited_once_with(session, TARGET_ID, CALLER_ID)
    assert session.committed == 1


def test_add_reviewer_rejects_unknown_employee_without_writing():
    session = FakeSession()
    error = rbac_routes.HTTPException(
        status_code=400,
        detail={"code": "NOT_OKTA_EMPLOYEE", "message": "Not an employee."},
    )
    with (
        patch.object(
            rbac_routes,
            "_lookup_okta_employee",
            new=AsyncMock(side_effect=error),
        ),
        patch.object(
            rbac_routes,
            "grant_reviewer",
            new=AsyncMock(),
        ) as grant,
    ):
        response = make_reviewer_client(session).post(
            "/api/rbac/reviewers", json={"emails": ["outside@example.com"]}
        )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "NOT_OKTA_EMPLOYEE"
    grant.assert_not_awaited()
    assert session.committed == 0


def test_remove_reviewer_soft_revokes_the_grant():
    session = FakeSession()
    with patch.object(rbac_routes, "revoke_reviewer", new=AsyncMock(return_value=None)) as revoke:
        response = make_reviewer_client(session).delete(f"/api/rbac/reviewers/{TARGET_ID}")

    assert response.status_code == 200
    assert response.json() == {"userId": str(TARGET_ID), "revoked": True}
    revoke.assert_awaited_once_with(session, TARGET_ID, CALLER_ID, allow_any=False)
    assert session.committed == 1


def test_remove_reviewer_rejects_an_invalid_user_id():
    session = FakeSession()
    response = make_reviewer_client(session).delete("/api/rbac/reviewers/not-a-uuid")

    assert response.status_code == 422
    assert session.committed == 0


def test_remove_reviewers_revokes_multiple_users_in_one_commit():
    session = FakeSession()
    second_id = uuid.UUID("33333333-3333-3333-3333-333333333333")
    with patch.object(rbac_routes, "revoke_reviewer", new=AsyncMock(return_value=None)) as revoke:
        response = make_reviewer_client(session).request(
            "DELETE",
            "/api/rbac/reviewers",
            json={"userIds": [str(TARGET_ID), str(second_id)]},
        )

    assert response.status_code == 200
    assert response.json() == {
        "reviewers": [
            {"userId": str(TARGET_ID), "revoked": True},
            {"userId": str(second_id), "revoked": True},
        ]
    }
    assert revoke.await_args_list == [
        ((session, TARGET_ID, CALLER_ID), {"allow_any": False}),
        ((session, second_id, CALLER_ID), {"allow_any": False}),
    ]
    assert session.committed == 1
    assert session.rolled_back == 0


def test_remove_reviewers_deduplicates_ids():
    session = FakeSession()
    with patch.object(rbac_routes, "revoke_reviewer", new=AsyncMock(return_value=None)) as revoke:
        response = make_reviewer_client(session).request(
            "DELETE",
            "/api/rbac/reviewers",
            json={"userIds": [str(TARGET_ID), str(TARGET_ID)]},
        )

    assert response.status_code == 200
    revoke.assert_awaited_once_with(session, TARGET_ID, CALLER_ID, allow_any=False)
    assert session.committed == 1


def test_remove_reviewers_validates_all_ids_before_writing():
    session = FakeSession()
    with patch.object(rbac_routes, "revoke_reviewer", new=AsyncMock()) as revoke:
        response = make_reviewer_client(session).request(
            "DELETE",
            "/api/rbac/reviewers",
            json={"userIds": [str(TARGET_ID), "not-a-uuid"]},
        )

    assert response.status_code == 422
    revoke.assert_not_awaited()
    assert session.committed == 0


def test_remove_reviewers_rolls_back_when_any_revoke_fails():
    session = FakeSession()
    second_id = uuid.UUID("33333333-3333-3333-3333-333333333333")
    with patch.object(
        rbac_routes,
        "revoke_reviewer",
        new=AsyncMock(side_effect=[None, rbac.CannotRevokeReviewer()]),
    ):
        response = make_reviewer_client(session).request(
            "DELETE",
            "/api/rbac/reviewers",
            json={"userIds": [str(TARGET_ID), str(second_id)]},
        )

    assert response.status_code == 403
    assert session.rolled_back == 1
    assert session.committed == 0


@pytest.mark.parametrize(
    ("error", "status_code", "code"),
    [
        (rbac.NotAReviewer(), 404, "NOT_A_REVIEWER"),
        (rbac.NoSuchUser(), 404, "NO_SUCH_USER"),
    ],
)
def test_remove_reviewers_returns_structured_not_found_errors(error, status_code, code):
    session = FakeSession()
    with patch.object(
        rbac_routes,
        "revoke_reviewer",
        new=AsyncMock(side_effect=error),
    ):
        response = make_reviewer_client(session).request(
            "DELETE",
            "/api/rbac/reviewers",
            json={"userIds": [str(TARGET_ID)]},
        )

    assert response.status_code == status_code
    assert response.json()["detail"]["code"] == code
    assert session.rolled_back == 1
    assert session.committed == 0


def test_super_admin_can_remove_any_reviewers_in_batch():
    session = FakeSession()
    principal = rbac.Principal(
        user_id=CALLER_ID,
        email=CALLER_EMAIL,
        is_super_admin=True,
        groups=[],
    )
    with patch.object(rbac_routes, "revoke_reviewer", new=AsyncMock(return_value=None)) as revoke:
        response = make_reviewer_client(session, principal).request(
            "DELETE",
            "/api/rbac/reviewers",
            json={"userIds": [str(TARGET_ID)]},
        )

    assert response.status_code == 200
    revoke.assert_awaited_once_with(session, TARGET_ID, CALLER_ID, allow_any=True)


def test_super_admin_can_remove_a_single_reviewer():
    session = FakeSession()
    principal = rbac.Principal(
        user_id=CALLER_ID,
        email=CALLER_EMAIL,
        is_super_admin=True,
        groups=[],
    )
    with patch.object(rbac_routes, "revoke_reviewer", new=AsyncMock(return_value=None)) as revoke:
        response = make_reviewer_client(session, principal).delete(
            f"/api/rbac/reviewers/{TARGET_ID}"
        )

    assert response.status_code == 200
    revoke.assert_awaited_once_with(session, TARGET_ID, CALLER_ID, allow_any=True)


def test_list_reviewers_disables_remove_for_grants_created_by_someone_else():
    session = FakeSession()
    with patch.object(
        rbac_routes,
        "list_reviewers",
        new=AsyncMock(return_value=[reviewer_row(granted_by=TARGET_ID)]),
    ):
        response = make_reviewer_client(session).get("/api/rbac/reviewers")

    assert response.status_code == 200
    assert response.json()[0]["canRemove"] is False


def test_add_reviewers_saves_multiple_users_in_one_commit():
    session = FakeSession()
    second_id = uuid.UUID("33333333-3333-3333-3333-333333333333")
    emails = [TARGET_EMAIL, "second@okta.com"]
    with (
        patch.object(
            rbac_routes,
            "_lookup_okta_employee",
            new=AsyncMock(side_effect=["Review User", "Second User"]),
        ),
        patch.object(
            rbac_routes,
            "provision_user_by_email",
            new=AsyncMock(
                side_effect=[
                    (TARGET_ID, "active", False),
                    (second_id, "active", True),
                ]
            ),
        ),
        patch.object(
            rbac_routes,
            "grant_reviewer",
            new=AsyncMock(side_effect=[True, True]),
        ) as grant,
    ):
        response = make_reviewer_client(session).post(
            "/api/rbac/reviewers", json={"emails": emails}
        )

    assert response.status_code == 200
    assert [row["email"] for row in response.json()["reviewers"]] == emails
    assert grant.await_count == 2
    assert session.committed == 1


def test_add_reviewers_rolls_back_when_second_addition_fails():
    session = FakeSession()
    with (
        patch.object(
            rbac_routes,
            "_lookup_okta_employee",
            new=AsyncMock(side_effect=["Review User", "Second User"]),
        ),
        patch.object(
            rbac_routes,
            "provision_user_by_email",
            new=AsyncMock(
                side_effect=[
                    (TARGET_ID, "active", False),
                    RuntimeError("database failure"),
                ]
            ),
        ),
        patch.object(
            rbac_routes,
            "grant_reviewer",
            new=AsyncMock(return_value=True),
        ),
    ):
        response = make_reviewer_client(session).post(
            "/api/rbac/reviewers",
            json={"emails": [TARGET_EMAIL, "second@okta.com"]},
        )

    assert response.status_code == 500
    assert session.rolled_back == 1
    assert session.committed == 0


def test_update_reviewers_adds_and_removes_in_one_commit():
    session = FakeSession()
    with (
        patch.object(
            rbac_routes,
            "_lookup_okta_employee",
            new=AsyncMock(return_value="Review User"),
        ),
        patch.object(
            rbac_routes,
            "provision_user_by_email",
            new=AsyncMock(return_value=(TARGET_ID, "active", False)),
        ),
        patch.object(
            rbac_routes,
            "grant_reviewer",
            new=AsyncMock(return_value=True),
        ),
        patch.object(
            rbac_routes,
            "revoke_reviewer",
            new=AsyncMock(return_value=None),
        ) as revoke,
    ):
        response = make_reviewer_client(session).patch(
            "/api/rbac/reviewers",
            json={
                "addEmails": [TARGET_EMAIL],
                "removeUserIds": ["33333333-3333-3333-3333-333333333333"],
            },
        )

    assert response.status_code == 200
    assert response.json()["added"][0]["email"] == TARGET_EMAIL
    assert response.json()["removed"] == [
        {
            "userId": "33333333-3333-3333-3333-333333333333",
            "revoked": True,
        }
    ]
    revoke.assert_awaited_once()
    assert session.committed == 1
    assert session.rolled_back == 0


def test_update_reviewers_rolls_back_additions_when_removal_fails():
    session = FakeSession()
    with (
        patch.object(
            rbac_routes,
            "_lookup_okta_employee",
            new=AsyncMock(return_value="Review User"),
        ),
        patch.object(
            rbac_routes,
            "provision_user_by_email",
            new=AsyncMock(return_value=(TARGET_ID, "active", False)),
        ),
        patch.object(
            rbac_routes,
            "grant_reviewer",
            new=AsyncMock(return_value=True),
        ),
        patch.object(
            rbac_routes,
            "revoke_reviewer",
            new=AsyncMock(side_effect=rbac.CannotRevokeReviewer()),
        ),
    ):
        response = make_reviewer_client(session).patch(
            "/api/rbac/reviewers",
            json={
                "addEmails": [TARGET_EMAIL],
                "removeUserIds": ["33333333-3333-3333-3333-333333333333"],
            },
        )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "REVIEWER_REMOVE_FORBIDDEN"
    assert session.rolled_back == 1
    assert session.committed == 0


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"addEmails": [f"reviewer-{index}@okta.com" for index in range(101)]},
    ],
)
def test_update_reviewers_rejects_empty_or_oversized_requests(body):
    session = FakeSession()
    response = make_reviewer_client(session).patch("/api/rbac/reviewers", json=body)

    assert response.status_code == 422
    assert session.committed == 0


def test_remove_reviewer_rejects_non_creator():
    session = FakeSession()
    with patch.object(
        rbac_routes,
        "revoke_reviewer",
        new=AsyncMock(side_effect=rbac.CannotRevokeReviewer()),
    ):
        response = make_reviewer_client(session).delete(f"/api/rbac/reviewers/{TARGET_ID}")

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "REVIEWER_REMOVE_FORBIDDEN"
    assert session.committed == 0


def test_super_admin_can_start_a_role_assumption():
    session = FakeSession()
    principal = rbac.Principal(
        user_id=CALLER_ID,
        email=CALLER_EMAIL,
        is_super_admin=True,
        groups=[],
    )
    expires_at = datetime(2026, 9, 26, 18, 0, tzinfo=timezone.utc)
    with patch.object(
        rbac_routes,
        "start_role_assumption",
        new=AsyncMock(return_value=("skill_sme", expires_at)),
    ) as start:
        response = make_assumption_client(session, principal).post(
            "/api/rbac/role-assumption",
            json={"role": "skill_sme"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "active": True,
        "role": "skill_sme",
        "expiresAt": "2026-09-26T18:00:00Z",
    }
    start.assert_awaited_once_with(session, CALLER_ID, "skill_sme")
    assert session.committed == 1


@pytest.mark.parametrize("role", ["owner", "any_user"])
def test_the_other_assumable_roles_can_be_started(role):
    session = FakeSession()
    principal = rbac.Principal(
        user_id=CALLER_ID, email=CALLER_EMAIL, is_super_admin=True, groups=[]
    )
    response = make_assumption_client(session, principal).post(
        "/api/rbac/role-assumption", json={"role": role}
    )

    assert response.status_code == 200
    assert response.json()["role"] == role


@pytest.mark.parametrize("role", ["super_admin", "root"])
def test_starting_an_unassumable_role_is_rejected(role):
    """super_admin would bypass every ownership check, so it is rejected like any unknown
    role, before anything is written."""
    session = FakeSession()
    principal = rbac.Principal(
        user_id=CALLER_ID, email=CALLER_EMAIL, is_super_admin=True, groups=[]
    )
    response = make_assumption_client(session, principal).post(
        "/api/rbac/role-assumption", json={"role": role}
    )

    assert response.status_code == 422
    assert session.committed == 0
    assert not any("INSERT INTO studio_role_assumption" in sql for sql in session.sql)


async def test_start_role_assumption_raises_for_super_admin_and_the_route_maps_it_to_400():
    session = FakeSession()
    principal = rbac.Principal(
        user_id=CALLER_ID, email=CALLER_EMAIL, is_super_admin=True, groups=[]
    )
    with patch.object(
        rbac_routes,
        "start_role_assumption",
        new=AsyncMock(side_effect=rbac.CannotAssumeRole("not assumable")),
    ):
        response = make_assumption_client(session, principal).post(
            "/api/rbac/role-assumption", json={"role": "skill_sme"}
        )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "INVALID_ROLE"


def test_assumed_super_admin_can_revert_to_their_actor_identity():
    """The real actor's identity never changes now — 'reverting' just ends the simulation for
    the same user_id/email that were already theirs."""
    session = FakeSession()
    principal = rbac.Principal(
        user_id=CALLER_ID,
        email=CALLER_EMAIL,
        is_super_admin=False,
        groups=[],
        assumed_role="skill_sme",
    )
    with patch.object(
        rbac_routes,
        "stop_role_assumption",
        new=AsyncMock(return_value=True),
    ) as stop:
        response = make_assumption_client(session, principal).delete("/api/rbac/role-assumption")

    assert response.status_code == 204
    stop.assert_awaited_once_with(session, CALLER_ID)
    assert session.committed == 1


# ── strict enforcement: the reason these routes don't reuse the plain guard ───


@pytest.mark.parametrize(
    "path,method",
    [
        ("/api/rbac/super-admins", "get"),
        ("/api/rbac/super-admins", "post"),
        ("/api/rbac/users", "get"),
    ],
)
def test_these_routes_are_closed_to_a_non_admin(path, method):
    """Granting privilege must block a non-admin unconditionally."""
    session = FakeSession(caller_is_admin=False)
    # Only POST carries a body; TestClient.get() rejects a `json` kwarg outright.
    kwargs = {"json": {"email": TARGET_EMAIL}} if method == "post" else {}
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = getattr(make_client(session), method)(path, **kwargs)

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_these_routes_are_closed_to_an_anonymous_caller():
    session = FakeSession(caller_is_admin=False)
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).post("/api/rbac/super-admins", json={"email": TARGET_EMAIL})

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "NOT_AUTHENTICATED"
    assert session.grants == []  # nothing was written


def test_deactivated_admin_is_refused():
    session = FakeSession(identity=(CALLER_ID, CALLER_EMAIL, "deactivated"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/rbac/super-admins")
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "USER_DEACTIVATED"


# ── GET /access ──────────────────────────────────────────────────────────────


def test_access_reports_admin():
    session = FakeSession(caller_is_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/rbac/access", headers=AUTH)

    assert resp.status_code == 200
    body = resp.json()
    assert body["isSuperAdmin"] is True
    assert body["email"] == CALLER_EMAIL
    # No `authenticated` field: it could only ever be true, since this route 401s otherwise.
    assert "authenticated" not in body


def test_access_reports_global_reviewer_independently_from_super_admin():
    session = FakeSession(
        caller_is_admin=False,
        caller_is_reviewer=True,
        policy_rows_by_key={
            "skill:read": SimpleNamespace(min_role="owner", filter_by_owner=True),
        },
        live_skill_ids=["Alpha", "Beta"],
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/rbac/access", headers=AUTH)

    assert resp.status_code == 200
    assert resp.json()["isSuperAdmin"] is False
    assert resp.json()["isReviewer"] is True
    assert resp.json()["policies"]["skill:read"]["allowed"] is True
    assert resp.json()["policies"]["skill:read"]["skillNames"] == ["Alpha", "Beta"]


def test_access_is_200_for_a_non_admin_not_403():
    """The UI asks this to decide whether to show the admin screen — 403 would be an error."""
    session = FakeSession(caller_is_admin=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/rbac/access", headers=AUTH)

    assert resp.status_code == 200
    assert resp.json()["isSuperAdmin"] is False


def test_access_401s_when_unauthenticated():
    """Not 200-with-a-flag.

    An expired token is the case that decides this: as a 200 it renders "signed in, but you have
    lost admin", which is alarming and untrue. A 401 gets re-authentication from whatever generic
    handling the frontend already has, without it needing a branch for a response field.
    """
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).get("/api/rbac/access")

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "NOT_AUTHENTICATED"


def test_access_401s_for_a_deactivated_user():
    session = FakeSession(identity=(CALLER_ID, CALLER_EMAIL, "deactivated"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/rbac/access", headers=AUTH)

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "USER_DEACTIVATED"


# ── GET /access: the ownership inventory ─────────────────────────────────────
#
# Presentation only, and that is the thing worth defending: an id reported here that the matching
# guard then refuses is a button that 403s on click. So these tests pin what is REPORTED rather
# than what is permitted — live grants and derived ownership, never entities a caller can only
# reach through the super_admin override.


def access(session):
    """GET /api/rbac/access as an authenticated caller."""
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        return make_client(session).get("/api/rbac/access", headers=AUTH)


def test_access_groups_ownership_by_entity_type():
    session = FakeSession(owner_grants=[("skill", SKILL_A), ("skill", SKILL_B)])
    resp = access(session)

    assert resp.status_code == 200
    assert resp.json()["ownership"] == {"skill": [SKILL_A, SKILL_B]}


def test_access_reports_no_ownership_as_an_empty_map_not_null():
    """The UI indexes into this, so absent-vs-empty is the difference between a render and a
    crash. A caller with no ownership is the common case, not an edge case."""
    session = FakeSession(owner_grants=[])
    body = access(session).json()

    assert body["ownership"] == {}


def test_access_drops_a_grant_whose_skill_was_soft_deleted():
    """delete_skill sets deleted_at and leaves the grant row, so the filter is the only thing
    keeping deleted Expert Agents out of the inventory."""
    session = FakeSession(
        owner_grants=[("skill", SKILL_A), ("skill", SKILL_B)], live_skill_ids=[SKILL_A]
    )
    assert access(session).json()["ownership"] == {"skill": [SKILL_A]}


def test_access_omits_a_type_whose_every_grant_is_dangling():
    session = FakeSession(owner_grants=[("skill", SKILL_A)], live_skill_ids=[])
    body = access(session).json()

    assert body["ownership"] == {}
    # No owned skills means nothing to derive evals from, so that query must not run either.
    assert not any("FROM eval_jobs" in s for s in session.sql)


def test_access_reports_an_unregistered_entity_type_unfiltered():
    """A grant on a type with no liveness SQL must degrade to reporting it, not to a 500.

    entity_exists raises NotImplementedError in the same situation, deliberately — there the
    guess changes an authorization decision. Here it changes a hint, and the first `tool` grant
    ever written must not take down the endpoint the UI boots from.
    """
    session = FakeSession(owner_grants=[("tool", TOOL_ID)])
    resp = access(session)

    assert resp.status_code == 200
    assert resp.json()["ownership"] == {"tool": [TOOL_ID]}


def test_access_gives_a_super_admin_only_their_real_grants():
    """Their override is reported once, as isSuperAdmin. Enumerating the catalog into `ownership`
    would be unbounded and would claim grants that do not exist — the honesty rule
    eval_permissions follows for `isOwner`."""
    session = FakeSession(caller_is_admin=True, owner_grants=[("skill", SKILL_A)])
    body = access(session).json()

    assert body["isSuperAdmin"] is True
    assert body["ownership"] == {"skill": [SKILL_A]}


def test_access_never_derives_eval_ownership():
    """The removed inventory, pinned as an absence rather than by deleting its tests.

    An eval run has no owner. Whether a caller may start or cancel one is asked per request off
    the Expert Agents it covers (require_owns_any_skill / require_eval_owner). This endpoint used
    to answer the reverse question — every eval a caller could touch — which put a count that
    grows per RUN into the payload the UI boots from, and then needed a 500-row cap plus a flag
    admitting the cap had been hit before it was honest.

    `eval_rows` is populated on purpose: the FakeSession will happily answer an eval_jobs query,
    so a reintroduced derivation fails on the key below rather than passing because the fake had
    nothing to return.
    """
    session = FakeSession(owner_grants=[("skill", SKILL_A)], eval_rows=[EVAL_1, EVAL_2])
    body = access(session).json()

    assert body["ownership"] == {"skill": [SKILL_A]}
    assert not any("eval_jobs" in s for s in session.sql), "eval_jobs was queried"


def test_access_has_no_truncation_field():
    """`truncated` existed only to admit the eval cap. Nothing is capped now, and a field that is
    permanently [] would tell a client some list can still be incomplete."""
    assert "truncated" not in access(FakeSession(owner_grants=[])).json()


def test_access_keeps_its_original_fields():
    """The inventory was added to an endpoint the UI already depends on; it must stay additive."""
    session = FakeSession(caller_is_admin=False, owner_grants=[("skill", SKILL_A)])
    body = access(session).json()

    assert body["isSuperAdmin"] is False
    assert body["email"] == CALLER_EMAIL


# ── GET /access: effectiveRole (BTGAI-3773) ─────────────────────────────────
#
# What the UI keys its "access required" state on. `any_user` is the absence of every grant,
# so the tests that matter most are the ones proving a real-but-weak grant is NOT reported
# as no role.


def test_access_reports_any_user_for_a_caller_with_no_grants():
    body = access(FakeSession(caller_is_admin=False, owner_grants=[])).json()

    assert body["effectiveRole"] == "any_user"


def test_access_reports_super_admin():
    body = access(FakeSession(caller_is_admin=True)).json()

    assert body["effectiveRole"] == "super_admin"


def test_access_reports_owner_for_a_live_owner_grant():
    session = FakeSession(caller_is_admin=False, owner_grants=[("skill", SKILL_A)])

    assert access(session).json()["effectiveRole"] == "owner"


def test_access_reports_skill_sme_for_an_sme_only_caller():
    """The case `ownership` alone cannot answer — an SME owns nothing."""
    session = FakeSession(
        caller_is_admin=False, owner_grants=[], sme_skill_names=["Account Support"]
    )
    body = access(session).json()

    assert body["ownership"] == {}
    assert body["effectiveRole"] == "skill_sme"


def test_access_reports_any_user_when_every_owner_grant_is_dangling():
    """A grant on a soft-deleted Expert Agent is not a role — same rule as `ownership`."""
    session = FakeSession(
        caller_is_admin=False, owner_grants=[("skill", SKILL_A)], live_skill_ids=[]
    )

    assert access(session).json()["effectiveRole"] == "any_user"


@pytest.mark.parametrize("assumed_role", ["owner", "skill_sme", "any_user"])
def test_access_reports_the_assumed_role_under_simulation(assumed_role):
    """A Super Admin assuming any_user must see what a no-role user sees, even though their
    real grants (owner here) would say otherwise. The assumed role is never a super admin."""
    expires_at = datetime(2026, 10, 15, 18, 0, tzinfo=timezone.utc)
    session = FakeSession(
        caller_is_admin=True,
        owner_grants=[("skill", SKILL_A)],
        active_assumption=(assumed_role, expires_at, expires_at),
    )
    with patch.object(rbac, "assume_role_enabled", return_value=True), patch.object(
        rbac_routes, "assume_role_enabled", return_value=True
    ):
        body = access(session).json()

    assert body["effectiveRole"] == assumed_role
    assert body["isSuperAdmin"] is False
    assert body["canAssumeRole"] is True


def test_access_reports_the_real_ownership_for_an_assumed_owner():
    """The UI must still offer the real user's own agents as editable while viewing as Owner."""
    expires_at = datetime(2026, 10, 15, 18, 0, tzinfo=timezone.utc)
    session = FakeSession(
        caller_is_admin=True,
        owner_grants=[("skill", SKILL_A)],
        active_assumption=("owner", expires_at, expires_at),
    )
    with patch.object(rbac, "assume_role_enabled", return_value=True):
        body = access(session).json()

    assert body["ownership"] == {"skill": [SKILL_A]}


@pytest.mark.parametrize("assumed_role", ["skill_sme", "any_user"])
def test_access_reports_no_ownership_for_a_strictly_simulated_role(assumed_role):
    expires_at = datetime(2026, 10, 15, 18, 0, tzinfo=timezone.utc)
    session = FakeSession(
        caller_is_admin=True,
        owner_grants=[("skill", SKILL_A)],
        active_assumption=(assumed_role, expires_at, expires_at),
    )
    with patch.object(rbac, "assume_role_enabled", return_value=True):
        body = access(session).json()

    assert body["ownership"] == {}


def owned_skills(session):
    """GET /api/rbac/owned-skills as an authenticated caller."""
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        return make_client(session).get("/api/rbac/owned-skills", headers=AUTH)


@pytest.mark.parametrize("assumed_role", ["skill_sme", "any_user"])
def test_owned_skills_is_empty_for_a_strictly_simulated_role(assumed_role):
    """Matches GET /access, which reports no ownership while simulating these roles."""
    expires_at = datetime(2026, 10, 15, 18, 0, tzinfo=timezone.utc)
    session = FakeSession(
        caller_is_admin=True,
        owner_grants=[("skill", SKILL_A)],
        active_assumption=(assumed_role, expires_at, expires_at),
    )
    with patch.object(rbac, "assume_role_enabled", return_value=True), patch.object(
        rbac_routes, "owned_skill_names_by_email", side_effect=AssertionError("must not be read")
    ):
        body = owned_skills(session).json()

    assert body == {"isSuperAdmin": False, "skills": []}


def test_owned_skills_returns_the_real_skills_for_an_assumed_owner():
    expires_at = datetime(2026, 10, 15, 18, 0, tzinfo=timezone.utc)
    session = FakeSession(
        caller_is_admin=True,
        owner_grants=[("skill", SKILL_A)],
        active_assumption=("owner", expires_at, expires_at),
    )
    with patch.object(rbac, "assume_role_enabled", return_value=True), patch.object(
        rbac_routes, "owned_skill_names_by_email", return_value=["My Skill"]
    ):
        body = owned_skills(session).json()

    assert body == {"isSuperAdmin": False, "skills": ["My Skill"]}


# ── GET /access: the policy-capability map (BTGAI-3248) ───────────────────────
#
# Same "presentation only" contract as ownership above: allowed=True here does not mean a
# skill/chat/eval_run/dataset write will succeed for a non-owner, only that require_policy()'s
# min_role half of the decision would not block it. The real per-request check is unchanged.


def test_access_reports_every_known_key_even_with_no_rows_configured():
    """Unlike `ownership`, absence is not per-caller — a policy floor is a property of the
    deploy tier, so every key this build knows about is always present."""
    body = access(FakeSession()).json()

    assert set(body["policies"]) == set(rbac_routes._POLICY_KEYS)


@pytest.mark.parametrize(
    "key", ["dashboard:read", "tools:read", "data:read", "coworkers:read"]
)
def test_access_reports_the_page_read_policies(key):
    """BTGAI-3773: the UI gates Dashboard, Tools, Data and Digital Coworkers on these, so they must be
    published and resolved like any other policy — open to a no-role caller only when the
    row's min_role is any_user."""
    no_role = FakeSession(caller_is_admin=False, owner_grants=[])
    assert access(no_role).json()["policies"][key]["allowed"] is False

    opened = FakeSession(
        caller_is_admin=False,
        owner_grants=[],
        policy_rows_by_key={key: SimpleNamespace(min_role="any_user", filter_by_owner=False)},
    )
    assert access(opened).json()["policies"][key]["allowed"] is True


def test_access_fails_closed_for_an_unseeded_pair():
    """Mirrors require_policy()'s own fail-closed default — a missing row must never report
    allowed=True for a non-admin."""
    session = FakeSession(caller_is_admin=False, policy_rows_by_key={})
    entry = access(session).json()["policies"]["chat:use"]

    assert entry == {"allowed": False, "filterByOwner": False, "skillNames": []}


def test_access_allows_a_non_admin_when_min_role_is_owner():
    session = FakeSession(
        caller_is_admin=False,
        owner_grants=[("skill", SKILL_A)],
        policy_rows_by_key={
            "chat:use": SimpleNamespace(min_role="owner", filter_by_owner=False),
        },
    )
    entry = access(session).json()["policies"]["chat:use"]

    assert entry == {"allowed": True, "filterByOwner": False, "skillNames": []}


def test_access_blocks_a_non_admin_when_min_role_is_super_admin():
    session = FakeSession(
        caller_is_admin=False,
        policy_rows_by_key={
            "chat:use": SimpleNamespace(min_role="super_admin", filter_by_owner=False),
        },
    )
    entry = access(session).json()["policies"]["chat:use"]

    assert entry == {"allowed": False, "filterByOwner": False, "skillNames": []}


def test_access_a_super_admin_is_allowed_regardless_of_min_role():
    """super_admin bypasses every floor — same convention as require_policy() itself."""
    session = FakeSession(
        caller_is_admin=True,
        policy_rows_by_key={
            "chat:use": SimpleNamespace(min_role="super_admin", filter_by_owner=False),
        },
    )
    entry = access(session).json()["policies"]["chat:use"]

    assert entry["allowed"] is True


def test_access_surfaces_filter_by_owner_for_feedback():
    session = FakeSession(
        caller_is_admin=False,
        owner_grants=[("skill", SKILL_A)],
        policy_rows_by_key={
            "feedback:read": SimpleNamespace(min_role="owner", filter_by_owner=True),
        },
    )
    entry = access(session).json()["policies"]["feedback:read"]

    assert entry["allowed"] is True
    assert entry["filterByOwner"] is True
    assert entry["skillNames"] == [SKILL_A]


def test_access_a_configured_pair_does_not_affect_an_unrelated_one():
    """Each key is resolved independently — a super_admin floor on one route must not leak
    into another route's entry."""
    session = FakeSession(
        caller_is_admin=False,
        policy_rows_by_key={
            "chat:use": SimpleNamespace(min_role="super_admin", filter_by_owner=False),
            "skill:create": SimpleNamespace(min_role="any_user", filter_by_owner=False),
        },
    )
    body = access(session).json()["policies"]

    assert body["chat:use"]["allowed"] is False
    assert body["skill:create"]["allowed"] is True


# ── the published key space ──────────────────────────────────────────────────
#
# `ownership` documents its key space in the OpenAPI schema while accepting anything at runtime.
# That split is deliberate and is the whole subject of this section: the schema exists so a client
# can generate a keyed type, and the permissiveness exists so a label this build has never heard
# of cannot 500 the endpoint the UI boots from.


def _schema_root() -> dict:
    return rbac_routes.AccessResponse.model_json_schema()


def _schema(field: str) -> dict:
    return _schema_root()["properties"][field]


def test_ownership_publishes_its_key_space_as_property_names():
    """propertyNames is the JSON Schema 2020-12 construct for constraining an object's keys, and
    OpenAPI 3.1 — which this FastAPI emits — is that dialect, so it survives into the document."""
    assert _schema("ownership")["propertyNames"]["enum"] == rbac_routes._OWNERSHIP_KEYS


def test_the_published_keys_are_derived_from_the_enum_not_hand_listed():
    """Keeps the published list one hop from the database rather than two.

    StudioEntityType is already an unverified copy of the DB type; a second hand-written list here
    would be a copy of the copy, free to drift from it as well as from the migration. Deriving
    means only one place can be wrong.
    """
    assert rbac_routes._OWNERSHIP_KEYS == [t.value for t in StudioEntityType]


def test_eval_is_not_a_published_key():
    """The map holds `owner` grants and an eval run never has one.

    Publishing `eval` would advertise a key the endpoint cannot emit, and would invite a client to
    read its absence as "you may not cancel this" — which is the wrong answer, since that right is
    real and is decided per request off the parent Expert Agents.
    """
    assert "eval" not in _schema("ownership")["propertyNames"]["enum"]


def test_the_key_space_survives_into_the_served_openapi_document():
    """The model schema is not the contract — the served document is, and it is what a client
    generates types from.

    Worth its own check because propertyNames is only legal in OpenAPI 3.1 (JSON Schema
    2020-12). On a FastAPI old enough to emit 3.0 the keyword has nowhere valid to go, and the
    published key space would quietly vanish while every other test here still passed.
    """
    import main

    doc = main.app.openapi()
    assert doc["openapi"].startswith("3.1"), "propertyNames needs the 3.1 dialect"
    ownership = doc["components"]["schemas"]["AccessResponse"]["properties"]["ownership"]
    assert ownership["propertyNames"]["enum"] == rbac_routes._OWNERSHIP_KEYS


def test_reviewer_openapi_publishes_atomic_update_and_error_contracts():
    import main

    doc = main.app.openapi()
    reviewer_path = doc["paths"]["/api/rbac/reviewers"]
    patch_operation = reviewer_path["patch"]
    assert patch_operation["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/UpdateReviewersRequest"
    }
    assert patch_operation["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/UpdateReviewersResponse"
    }
    for status_code in ("400", "401", "403", "404", "502", "503", "504"):
        assert patch_operation["responses"][status_code]["content"]["application/json"][
            "schema"
        ] == {"$ref": "#/components/schemas/ApiErrorResponse"}

    single_delete = doc["paths"]["/api/rbac/reviewers/{user_id}"]["delete"]
    assert single_delete["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/RevokeReviewerResult"
    }


def test_policies_publishes_its_key_space_as_property_names():
    """Same construct as `ownership` above, for the BTGAI-3248 policy-capability map — but
    here the key space is truly closed (see _POLICY_CHECKS' docstring), not merely documented
    while runtime stays permissive."""
    assert _schema("policies")["propertyNames"]["enum"] == rbac_routes._POLICY_KEYS


def test_the_published_policy_keys_are_derived_from_the_call_sites_not_hand_listed():
    """_POLICY_KEYS is derived from _POLICY_CHECKS, which names the exact enum members
    require_policy()/get_policy() are actually called with — see skills/routes.py and
    eval_routes.py. Keeps this list one hop from the real wiring rather than a second,
    independently-maintained copy of it."""
    assert rbac_routes._POLICY_KEYS == [
        f"{resource.value}:{action.value}" for resource, action in rbac_routes._POLICY_CHECKS
    ]


# ── the published documentation ──────────────────────────────────────────────
#
# The `#` comments on AccessResponse are for maintainers and nothing checks them. The
# `description=` text and the example ARE the published contract, and they rot the same way any
# uncompiled prose does — so the checks below are structural rather than about wording.


def test_every_field_of_the_access_payload_is_documented():
    """A field with no description reaches a client as a bare name and a type.

    The backstop, not a one-off: add a field to AccessResponse and this fails until it says what
    the field means. That matters most for the fields whose contract is counter-intuitive — an
    admin's `ownership` under-reporting what they may do, and eval ids being absent from it for a
    reason that has nothing to do with whether the caller may act on them.
    """
    for name, field in _schema_root()["properties"].items():
        assert field.get("description"), f"AccessResponse.{name} has no description"


def test_the_example_still_validates_against_the_model():
    """A hand-written example is the one part of the schema nothing else parses, so it rots
    silently: renaming a field or tightening a type leaves Swagger advertising a payload the
    endpoint cannot produce, and the first person to notice is a client author."""
    (example,) = _schema_root()["examples"]
    assert rbac_routes.AccessResponse(**example).model_dump() == example


def test_the_example_only_uses_documented_keys():
    """The example and propertyNames answer the same question. If they disagree, whichever one a
    reader trusts, they learn something false."""
    (example,) = _schema_root()["examples"]
    assert set(example["ownership"]) <= set(rbac_routes._OWNERSHIP_KEYS)


def test_the_example_shows_more_than_one_entity_type():
    """One key would read as "this map is about Expert Agents", which it is not — it is about
    every grantable type, and a client keying off it needs to expect several."""
    (example,) = _schema_root()["examples"]
    assert len(example["ownership"]) > 1


def test_an_undocumented_entity_type_still_serialises():
    """The reason the annotation is Dict[str, ...] and not Dict[StudioEntityType, ...].

    A rolling deploy can leave the database a migration ahead of an instance. Under the enum,
    Pydantic would raise while serialising the response for precisely those callers who hold a
    grant on the new type — a 500 on the endpoint the UI boots from, presenting as a
    user-specific mystery. Being merely undocumented for one build is the cheaper failure.
    """
    body = rbac_routes.AccessResponse(
        isSuperAdmin=False,
        email=CALLER_EMAIL,
        effectiveRole="owner",
        ownership={"space": [SKILL_A]},
    ).model_dump()

    assert body["ownership"] == {"space": [SKILL_A]}


# ── GET /super-admins ────────────────────────────────────────────────────────


def test_list_marks_the_caller_as_self():
    session = FakeSession(
        admin_rows=[admin_row(), admin_row(user_id=TARGET_ID, email=TARGET_EMAIL)]
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/rbac/super-admins", headers=AUTH)

    assert resp.status_code == 200
    body = resp.json()
    assert [e["email"] for e in body] == [CALLER_EMAIL, TARGET_EMAIL]
    assert [e["isSelf"] for e in body] == [True, False]
    assert body[0]["grantedByEmail"] == "platform@okta.com"


# ── POST /super-admins ───────────────────────────────────────────────────────


def test_grant_provisions_a_user_who_has_never_signed_in():
    session = FakeSession(provisioned=(TARGET_ID, "active", True))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/rbac/super-admins", headers=AUTH, json={"email": TARGET_EMAIL}
        )

    assert resp.status_code == 200
    assert resp.json() == {
        "userId": str(TARGET_ID),
        "email": TARGET_EMAIL,
        "granted": True,
        "userCreated": True,
    }
    assert len(session.grants) == 1
    assert session.committed == 1


def test_grant_is_idempotent():
    session = FakeSession(already_granted=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/rbac/super-admins", headers=AUTH, json={"email": TARGET_EMAIL}
        )

    assert resp.status_code == 200
    assert resp.json()["granted"] is False


def test_grant_normalizes_the_email():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/rbac/super-admins", headers=AUTH, json={"email": "  NewAdmin@Okta.COM "}
        )
    assert resp.json()["email"] == TARGET_EMAIL


def test_grant_rejects_a_non_email():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/rbac/super-admins", headers=AUTH, json={"email": "not-an-email"}
        )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "INVALID_EMAIL"
    assert session.grants == []


def test_grant_to_a_deactivated_user_is_refused_and_rolled_back():
    """Granting would be a lie: resolve_principal refuses them at 401 regardless."""
    session = FakeSession(target_status="deactivated")
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/rbac/super-admins", headers=AUTH, json={"email": TARGET_EMAIL}
        )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "TARGET_DEACTIVATED"
    # The provisioning insert must not survive as a bare identity row.
    assert session.rolled_back == 1
    assert session.committed == 0


# ── DELETE /super-admins/{user_id} ───────────────────────────────────────────


def test_revoke_soft_deletes():
    session = FakeSession(live_admins=[CALLER_ID, TARGET_ID])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"/api/rbac/super-admins/{TARGET_ID}", headers=AUTH)

    assert resp.status_code == 200
    assert resp.json() == {"userId": str(TARGET_ID), "revoked": True}
    assert len(session.revokes) == 1
    # Typed column, so the bind is a UUID rather than the string the hand-written cast took.
    assert session.revokes[0]["revoked_by"] == CALLER_ID
    # Soft revoke: an UPDATE, never a DELETE.
    assert not any("DELETE FROM studio_role_assignment" in s for s in session.sql)


def test_cannot_revoke_self():
    session = FakeSession(live_admins=[CALLER_ID, TARGET_ID])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"/api/rbac/super-admins/{CALLER_ID}", headers=AUTH)

    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "CANNOT_REVOKE_SELF"
    assert session.revokes == []


def test_cannot_revoke_the_last_super_admin():
    """With no STUDIO_BOOTSTRAP_ADMINS floor, zero admins is unrecoverable without DB access."""
    session = FakeSession(live_admins=[TARGET_ID])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"/api/rbac/super-admins/{TARGET_ID}", headers=AUTH)

    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "LAST_SUPER_ADMIN"
    assert session.revokes == []


def test_revoke_someone_who_is_not_an_admin():
    session = FakeSession(live_admins=[CALLER_ID], target_exists=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"/api/rbac/super-admins/{TARGET_ID}", headers=AUTH)

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NOT_A_SUPER_ADMIN"


def test_revoke_unknown_user():
    session = FakeSession(live_admins=[CALLER_ID], target_exists=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete(f"/api/rbac/super-admins/{TARGET_ID}", headers=AUTH)

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NO_SUCH_USER"


def test_revoke_non_uuid_is_404_not_500():
    """A bad path param must not reach CAST(... AS uuid), which raises in Postgres."""
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).delete("/api/rbac/super-admins/garbage", headers=AUTH)

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NO_SUCH_USER"


# ── GET /users ───────────────────────────────────────────────────────────────


def test_search_flags_existing_admins():
    session = FakeSession(
        search_rows=[
            SimpleNamespace(
                user_id=CALLER_ID,
                email=CALLER_EMAIL,
                display_name="An Admin",
                status="active",
                is_super_admin=True,
            ),
            SimpleNamespace(
                user_id=TARGET_ID,
                email=TARGET_EMAIL,
                display_name=None,
                status="active",
                is_super_admin=False,
            ),
        ]
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/rbac/users?q=ad", headers=AUTH)

    assert resp.status_code == 200
    assert [e["isSuperAdmin"] for e in resp.json()] == [True, False]


def test_search_escapes_like_wildcards():
    """A user typing % should search for a literal %, not match every row."""
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        make_client(session).get("/api/rbac/users?q=%25_x", headers=AUTH)

    ilike_sql = [s for s in session.sql if "ILIKE" in s]
    assert ilike_sql and "ESCAPE" in ilike_sql[0]


def test_search_limit_is_capped():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/rbac/users?q=a&limit=500", headers=AUTH)
    assert resp.status_code == 422  # ge/le validation, not a silent clamp


# ── PUT /policies/{resource}/{action} ─────────────────────────────────────────


def test_put_policy_is_closed_to_a_non_admin():
    """Granting/tightening privilege must block a non-admin unconditionally, same bar as
    every other write in this module."""
    session = FakeSession(caller_is_admin=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(
            "/api/rbac/policies/skill/create",
            json={"minRole": "super_admin"},
            headers=AUTH,
        )

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"
    assert session.policy_writes == []


def test_put_policy_is_closed_to_an_anonymous_caller():
    session = FakeSession(caller_is_admin=False)
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).put(
            "/api/rbac/policies/skill/create", json={"minRole": "super_admin"}
        )

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "NOT_AUTHENTICATED"
    assert session.policy_writes == []


def test_put_policy_upserts_and_returns_the_row():
    session = FakeSession(caller_is_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(
            "/api/rbac/policies/skill/create",
            json={"minRole": "super_admin", "filterByOwner": False},
            headers=AUTH,
        )

    assert resp.status_code == 200
    assert resp.json() == {
        "resource": "skill",
        "action": "create",
        "minRole": "super_admin",
        "filterByOwner": False,
    }
    assert len(session.policy_writes) == 1
    assert session.policy_writes[0]["resource"] == "skill"
    assert session.policy_writes[0]["action"] == "create"
    assert session.policy_writes[0]["min_role"] == "super_admin"
    assert session.committed == 1


def test_put_policy_emits_an_audit_event_for_a_previously_unseeded_row():
    """Mirrors skills.routes._audit's `skills_audit=True` convention — see
    test_skills_audit.py — with rbac_routes._audit's `rbac_audit=True` tag instead."""
    session = FakeSession(caller_is_admin=True, policy_row=None)
    with (
        patch.object(rbac, "_extract_claims", return_value=claims()),
        patch.object(rbac_routes, "audit") as audit_mock,
    ):
        make_client(session).put(
            "/api/rbac/policies/skill/create",
            json={"minRole": "super_admin", "filterByOwner": False},
            headers=AUTH,
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "rbac_policy.set"
    assert args[1] == CALLER_EMAIL
    assert kwargs["target_type"] == "rbac_policy"
    assert kwargs["target_id"] == "skill:create"
    assert kwargs["before"] is None
    assert kwargs["after"] == {"min_role": "super_admin", "filter_by_owner": False}
    assert kwargs["rbac_audit"] is True


def test_put_policy_audit_before_reflects_the_row_it_replaced():
    session = FakeSession(
        caller_is_admin=True,
        policy_row=SimpleNamespace(min_role="owner", filter_by_owner=False),
    )
    with (
        patch.object(rbac, "_extract_claims", return_value=claims()),
        patch.object(rbac_routes, "audit") as audit_mock,
    ):
        make_client(session).put(
            "/api/rbac/policies/skill/create",
            json={"minRole": "super_admin", "filterByOwner": False},
            headers=AUTH,
        )

    kwargs = audit_mock.call_args.kwargs
    assert kwargs["before"] == {"min_role": "owner", "filter_by_owner": False}
    assert kwargs["after"] == {"min_role": "super_admin", "filter_by_owner": False}


def test_put_policy_defaults_filter_by_owner_to_false():
    session = FakeSession(caller_is_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(
            "/api/rbac/policies/feedback/read",
            json={"minRole": "owner"},
            headers=AUTH,
        )

    assert resp.status_code == 200
    assert resp.json()["filterByOwner"] is False


def test_put_policy_rejects_an_unregistered_resource():
    """The path param is typed against StudioRbacResource, so an unknown value 422s before
    the handler runs — same protection require_policy()/get_policy() get at their own call
    sites, extended to the write side."""
    session = FakeSession(caller_is_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(
            "/api/rbac/policies/not_a_resource/create",
            json={"minRole": "super_admin"},
            headers=AUTH,
        )

    assert resp.status_code == 422
    assert session.policy_writes == []


def test_put_policy_rejects_an_unregistered_min_role():
    """minRole is a 4-value Literal — anything else 422s rather than reaching the database
    and relying on the studio_role cast to reject it."""
    session = FakeSession(caller_is_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(
            "/api/rbac/policies/skill/create",
            json={"minRole": "editor"},
            headers=AUTH,
        )

    assert resp.status_code == 422
    assert session.policy_writes == []


@pytest.mark.parametrize("min_role", ["any_user", "skill_sme"])
def test_put_policy_accepts_the_two_newer_min_role_values(min_role):
    """any_user and skill_sme are as valid as owner/super_admin at the request-model
    level — see PutRbacPolicyRequest's docstring for what each means."""
    session = FakeSession(caller_is_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(
            "/api/rbac/policies/skill/create",
            json={"minRole": min_role},
            headers=AUTH,
        )

    assert resp.status_code == 200
    assert session.policy_writes[0]["min_role"] == min_role


# ── audit events for privilege changes ───────────────────────────────────────
#
# Grant and revoke used to emit a plain `rbac_super_admin_*` log line. They now go through the
# shared audit() helper so SDM-3/SDM-4 (message="audit") and the rbac_audit tag see them.


def test_super_admin_grant_emits_an_audit_event():
    session = FakeSession(provisioned=(TARGET_ID, "active", True))
    with (
        patch.object(rbac, "_extract_claims", return_value=claims()),
        patch.object(rbac_routes, "audit") as audit_mock,
    ):
        make_client(session).post(
            "/api/rbac/super-admins", headers=AUTH, json={"email": TARGET_EMAIL}
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args == ("super_admin.grant", CALLER_EMAIL)
    assert kwargs["target_type"] == "user"
    assert kwargs["target_id"] == str(TARGET_ID)
    assert kwargs["target_email"] == TARGET_EMAIL
    assert kwargs["newly_granted"] is True
    assert kwargs["user_created"] is True
    assert kwargs["rbac_audit"] is True


def test_super_admin_revoke_emits_an_audit_event():
    session = FakeSession(live_admins=[CALLER_ID, TARGET_ID])
    with (
        patch.object(rbac, "_extract_claims", return_value=claims()),
        patch.object(rbac_routes, "audit") as audit_mock,
    ):
        make_client(session).delete(f"/api/rbac/super-admins/{TARGET_ID}", headers=AUTH)

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args == ("super_admin.revoke", CALLER_EMAIL)
    assert kwargs["target_id"] == str(TARGET_ID)
    assert kwargs["rbac_audit"] is True


def test_a_refused_revoke_emits_no_audit_event():
    """CANNOT_REVOKE_SELF changes nothing, so it must not read as a privilege change."""
    session = FakeSession(live_admins=[CALLER_ID, TARGET_ID])
    with (
        patch.object(rbac, "_extract_claims", return_value=claims()),
        patch.object(rbac_routes, "audit") as audit_mock,
    ):
        resp = make_client(session).delete(f"/api/rbac/super-admins/{CALLER_ID}", headers=AUTH)

    assert resp.status_code == 409
    audit_mock.assert_not_called()
