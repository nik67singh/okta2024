"""Tests for database-driven policy authorization and the static role hierarchy.

As in test_rbac_enforcement.py, the DB is faked by dispatching on SQL text rather than by
queueing return values in call order, so an assertion about ORDER (e.g. the super_admin
bypass happening before the policy lookup) can actually fail.
"""

import inspect
import uuid
from collections import namedtuple
from unittest.mock import patch

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

import middleware.rbac as rbac
from database import get_db
from enums import StudioRbacAction, StudioRbacResource
from tests.sqlcapture import render

AUTH = {"Authorization": "Bearer test-token"}
USER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
EMAIL = "builder@okta.com"
SUB = "00uBUILDER"
SKILL_A = "11111111-1111-1111-1111-111111111111"
SKILL_B = "33333333-3333-3333-3333-333333333333"

PolicyRow = namedtuple("PolicyRow", ["min_role", "filter_by_owner"])


class FakeResult:
    def __init__(self, value=None, row=None):
        self._value, self._row = value, row

    def scalar(self):
        return self._value

    def one_or_none(self):
        return self._row


class FakeSession:
    """Dispatches on SQL text so tests configure *state*, not call sequence.

    `policy_row` is what studio_rbac_policy would return for the (resource, action) the
    guard under test is bound to — None models an unseeded (resource, action).
    `scoped_roles` models live role assignments on at least one skill.
    """

    def __init__(
        self,
        *,
        identity=None,
        super_admin=False,
        reviewer=False,
        policy_row=None,
        scoped_roles=(),
        scoped_entity_ids=(),
    ):
        self.identity = identity
        self.super_admin = super_admin
        self.reviewer = reviewer
        self.policy_row = policy_row
        self.scoped_roles = set(scoped_roles)
        self.scoped_entity_ids = {str(entity_id) for entity_id in scoped_entity_ids}
        self.calls = []

    async def execute(self, stmt, params=None):
        sql, params = render(stmt, params)

        if "FROM studio_user" in sql:
            self.calls.append("identity")
            return FakeResult(row=self.identity)
        if "FROM studio_role_assignment" in sql and "entity_type IS NULL" in sql:
            self.calls.append("global_role")
            role = params.get("role")
            has_role = self.reviewer if role == "reviewer" else self.super_admin
            return FakeResult(value=1 if has_role else None)
        if "FROM studio_role_assignment" in sql:
            self.calls.append("scoped_role")
            roles = params.get("role") or []
            if isinstance(roles, str):
                roles = [roles]
            entity_id = params.get("entity_id")
            entity_matches = entity_id is None or str(entity_id) in self.scoped_entity_ids
            return FakeResult(
                value=1 if self.scoped_roles.intersection(roles) and entity_matches else None
            )
        if "FROM studio_rbac_policy" in sql:
            self.calls.append("policy")
            return FakeResult(row=self.policy_row)
        raise AssertionError(f"unexpected SQL: {sql[:160]}")

    async def commit(self):
        pass

    async def rollback(self):
        pass


def make_client(
    session,
    *,
    resource=StudioRbacResource.Skill,
    action=StudioRbacAction.Edit,
    path_param=None,
):
    """A minimal app exposing only require_policy, so a pass/fail here is never entangled
    with any route's own ownership guard — those are covered by their own test files.
    """
    guard = rbac.require_policy(resource, action, path_param=path_param)
    app = FastAPI()

    @app.post("/probe", dependencies=[Depends(guard)])
    async def _probe():
        return {"ok": True}

    @app.put("/skills/{skill_id}", dependencies=[Depends(guard)])
    async def _target_probe(skill_id: str):
        return {"ok": True, "skill_id": skill_id}

    async def _get_test_db():
        return session

    app.dependency_overrides[get_db] = _get_test_db
    return TestClient(app, raise_server_exceptions=False)


def reviewer_session(*, action, owner=False):
    return FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        reviewer=True,
        policy_row=PolicyRow(
            min_role=("skill_sme" if action == StudioRbacAction.Use else "any_user"),
            filter_by_owner=False,
        ),
        scoped_roles={"owner"} if owner else set(),
    )


@pytest.fixture(autouse=True)
def clear_cache():
    rbac._user_cache.clear()
    yield
    rbac._user_cache.clear()


def claims(sub=SUB, email=EMAIL):
    return {"sub": sub, "email": email}


def active(**kwargs):
    return FakeSession(identity=(USER_ID, EMAIL, "active"), **kwargs)


def test_reviewer_can_use_chat_without_a_scoped_skill_grant():
    session = reviewer_session(action=StudioRbacAction.Use)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(
            session,
            resource=StudioRbacResource.Chat,
            action=StudioRbacAction.Use,
        ).post("/probe", headers=AUTH)

    assert resp.status_code == 200


def test_reviewer_only_user_cannot_create_a_skill():
    session = reviewer_session(action=StudioRbacAction.Create)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(
            session,
            action=StudioRbacAction.Create,
        ).post("/probe", headers=AUTH)

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_reviewer_who_owns_a_skill_keeps_builder_permissions():
    session = reviewer_session(action=StudioRbacAction.Create, owner=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(
            session,
            action=StudioRbacAction.Create,
        ).post("/probe", headers=AUTH)

    assert resp.status_code == 200


def test_reviewer_with_only_a_deleted_skill_is_not_treated_as_a_builder():
    class DeletedSkillSession(FakeSession):
        async def execute(self, stmt, params=None):
            sql, _ = render(stmt, params)
            if "JOIN skill" in sql and "FROM studio_role_assignment" in sql:
                return FakeResult(value=None)
            return await super().execute(stmt, params)

    session = DeletedSkillSession(
        identity=(USER_ID, EMAIL, "active"),
        reviewer=True,
        policy_row=PolicyRow(min_role="any_user", filter_by_owner=False),
        scoped_roles={"owner"},
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session, action=StudioRbacAction.Create).post(
            "/probe", headers=AUTH
        )

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_owner_policy_allows_an_owner():
    session = active(
        policy_row=PolicyRow(min_role="owner", filter_by_owner=False),
        scoped_roles={"owner"},
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 200


def test_owner_policy_blocks_a_skill_sme():
    session = active(
        policy_row=PolicyRow(min_role="owner", filter_by_owner=False),
        scoped_roles={"skill_sme"},
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 403


def test_target_scoped_owner_policy_allows_owner_of_target_skill():
    session = active(
        policy_row=PolicyRow(min_role="owner", filter_by_owner=True),
        scoped_roles={"owner"},
        scoped_entity_ids={SKILL_A},
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session, path_param="skill_id").put(f"/skills/{SKILL_A}", headers=AUTH)

    assert resp.status_code == 200


def test_target_scoped_owner_policy_blocks_owner_of_different_skill():
    session = active(
        policy_row=PolicyRow(min_role="owner", filter_by_owner=True),
        scoped_roles={"owner"},
        scoped_entity_ids={SKILL_A},
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session, path_param="skill_id").put(f"/skills/{SKILL_B}", headers=AUTH)

    assert resp.status_code == 403


def test_unfiltered_owner_policy_allows_owner_of_different_skill():
    session = active(
        policy_row=PolicyRow(min_role="owner", filter_by_owner=False),
        scoped_roles={"owner"},
        scoped_entity_ids={SKILL_A},
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session, path_param="skill_id").put(f"/skills/{SKILL_B}", headers=AUTH)

    assert resp.status_code == 200


def test_target_filtered_policy_fails_closed_when_target_is_missing():
    session = active(
        policy_row=PolicyRow(min_role="owner", filter_by_owner=True),
        scoped_roles={"owner"},
        scoped_entity_ids={SKILL_A},
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session, path_param="skill_id").post("/probe", headers=AUTH)

    assert resp.status_code == 403
    assert "scoped_role" not in session.calls


def test_blocks_non_admin_when_min_role_is_super_admin():
    session = active(policy_row=PolicyRow(min_role="super_admin", filter_by_owner=False))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_any_user_policy_allows_an_authenticated_user():
    session = active(policy_row=PolicyRow(min_role="any_user", filter_by_owner=False))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 200
    assert "scoped_role" not in session.calls


def test_allows_a_caller_with_a_skill_sme_grant_when_min_role_is_skill_sme():
    session = active(
        policy_row=PolicyRow(min_role="skill_sme", filter_by_owner=False),
        scoped_roles={"skill_sme"},
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 200
    assert "scoped_role" in session.calls


def test_owner_satisfies_a_skill_sme_policy():
    session = active(
        policy_row=PolicyRow(min_role="skill_sme", filter_by_owner=False),
        scoped_roles={"owner"},
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 200


def test_blocks_a_caller_without_a_skill_sme_grant_when_min_role_is_skill_sme():
    """Unlike min_role='owner'/'any_user', this is a REAL check require_policy() performs
    itself — a caller with no skill_sme grant anywhere must be denied, not deferred."""
    session = active(
        policy_row=PolicyRow(min_role="skill_sme", filter_by_owner=False),
        scoped_roles=set(),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_super_admin_bypasses_skill_sme_check_too():
    """The policy is dynamic, but a Super Admin needs no scoped grant to satisfy it."""
    session = active(
        super_admin=True,
        policy_row=PolicyRow(min_role="skill_sme", filter_by_owner=False),
        scoped_roles=set(),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 200
    assert "policy" in session.calls
    assert "scoped_role" not in session.calls


def test_missing_policy_blocks_a_super_admin_too():
    session = active(super_admin=True, policy_row=None)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 403
    assert "policy" in session.calls


def test_unauthenticated_is_401_before_any_policy_lookup():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 401
    assert "policy" not in session.calls


def test_missing_row_fails_closed():
    session = active(policy_row=None)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


# ── wiring: the floor is actually stacked on the routes BTGAI-3248 names ──────


def _iter_api_routes(routes):
    for route in routes:
        included = getattr(route, "original_router", None)
        if included is not None:
            yield from _iter_api_routes(included.routes)
        elif getattr(route, "methods", None) and hasattr(route, "dependant"):
            yield route
        elif hasattr(route, "routes"):
            yield from _iter_api_routes(route.routes)


def _policies_carried(dependant):
    """The (resource, action, entity_type, path_param) of every require_policy closure."""
    carried = set()
    for dep in dependant.dependencies:
        call = dep.call
        if getattr(call, "__qualname__", "").startswith("require_policy."):
            bound = inspect.getclosurevars(call).nonlocals
            carried.add(
                (
                    bound["resource"].value,
                    bound["action"].value,
                    bound["entity_type"].value,
                    bound["path_param"],
                )
            )
        carried |= _policies_carried(dep)
    return carried


_SKILL_EDIT = ("skill", "edit", "skill", "skill_id")
_SKILL_READ = ("skill", "read", "skill", None)

# (method, path) -> the exact (resource, action, entity_type, path_param) it must carry.
# Every require_policy closure shares one qualname, so only the closed-over arguments tell a
# read route from an edit route; swapping one policy for another must fail this test.
_POLICY_WIRED_ROUTES = {
    ("GET", "/api/skills"): _SKILL_READ,
    ("GET", "/api/skills/{skill_id}"): ("skill", "read", "skill", "skill_id"),
    ("GET", "/api/skills/{skill_id}/tools"): ("skill", "read", "skill", "skill_id"),
    ("GET", "/api/skills/{skill_id}/prompt"): ("skill", "read", "skill", "skill_id"),
    ("POST", "/api/skills"): ("skill", "create", "skill", None),
    ("POST", "/api/skills/{skill_id}/clone"): _SKILL_EDIT,
    ("PUT", "/api/skills/{skill_id}"): _SKILL_EDIT,
    ("PATCH", "/api/skills/{skill_id}/utterances/{utterance_id}"): _SKILL_EDIT,
    ("POST", "/api/skills/{skill_id}/utterances/bulk-delete"): _SKILL_EDIT,
    ("DELETE", "/api/skills/{skill_id}/utterances/{utterance_id}"): _SKILL_EDIT,
    ("DELETE", "/api/skills/{skill_id}"): _SKILL_EDIT,
    ("POST", "/api/skills/{skill_id}/tools"): _SKILL_EDIT,
    ("DELETE", "/api/skills/{skill_id}/tools/{tool_id}"): _SKILL_EDIT,
    ("POST", "/api/skills/{skill_id}/convert-escalation-rules/stream"): _SKILL_EDIT,
    ("POST", "/api/eval/run-routing"): ("eval_run", "run", "skill", None),
    ("POST", "/api/eval/experiments/{eval_id}/rerun"): ("eval_run", "run", "skill", None),
    ("POST", "/api/eval/datasets/upload"): ("dataset", "upload", "skill", None),
    ("POST", "/api/eval/feedback/parse"): ("feedback", "read", "skill", None),
    ("GET", "/api/eval/experiments/{session_id}/results"): ("eval_run", "read", "skill", None),
    ("GET", "/api/eval/status/{eval_id}"): ("eval_run", "read", "skill", None),
    ("GET", "/api/eval/experiments/{session_id}/detailed-results"): (
        "eval_run",
        "read",
        "skill",
        None,
    ),
    ("GET", "/api/eval/experiments/{session_id}/download"): ("eval_run", "read", "skill", None),
}


def test_the_named_btgai_3248_routes_carry_the_exact_policy():
    import main

    found = {}
    for route in _iter_api_routes(main.app.routes):
        path, methods = getattr(route, "path", None), getattr(route, "methods", None)
        if not path or not methods:
            continue
        for method in methods:
            if (method, path) in _POLICY_WIRED_ROUTES:
                found[(method, path)] = _policies_carried(route.dependant)

    missing = set(_POLICY_WIRED_ROUTES) - set(found)
    assert not missing, f"routes not registered: {sorted(missing)}"

    wrong = {
        key: carried for key, carried in found.items() if carried != {_POLICY_WIRED_ROUTES[key]}
    }
    assert not wrong, f"routes carrying the wrong policy: {wrong}"


# ── require_any_skill_sme() ───────────────────────────────────────────────────
#
# Not wired to any route today (require_policy()'s min_role='skill_sme' branch checks the
# same grant inline instead — see that function's docstring for why), but a standalone
# dependency mirroring require_any_skill_owner() exactly, one role down. Tested directly so
# it isn't unverified dead code, the same way require_any_skill_owner would be if nothing
# happened to call it either.


def make_sme_client(session):
    app = FastAPI()

    @app.post("/probe", dependencies=[Depends(rbac.require_any_skill_sme())])
    async def _probe():
        return {"ok": True}

    async def _get_test_db():
        return session

    app.dependency_overrides[get_db] = _get_test_db
    return TestClient(app, raise_server_exceptions=False)


def test_require_any_skill_sme_allows_a_caller_with_a_grant():
    session = active(scoped_roles={"skill_sme"})
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_sme_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 200


def test_require_any_skill_sme_blocks_a_caller_without_a_grant():
    session = active(scoped_roles=set())
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_sme_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_require_any_skill_sme_allows_a_super_admin_without_a_grant():
    session = active(super_admin=True, scoped_roles=set())
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_sme_client(session).post("/probe", headers=AUTH)

    assert resp.status_code == 200
    assert "skill_sme_grant" not in session.calls


# ── qualifying_skill_names_by_email() / qualifying_skill_ids() and min_role="any_user" ────
#
# any_user is not a studio_role_assignment grant at all — every skill qualifies, unscoped.
# Before this fix these two helpers routed it through _qualifying_scoped_roles (which only
# ever names skill_sme/owner), got back an empty role list, and returned an empty skill
# list — silently filtering out every skill for a policy that is supposed to grant everyone
# access regardless of ownership. Exercised directly against the helpers rather than through
# an HTTP route, since the bug lives entirely in this SQL-shape decision.

ALL_SKILLS_USER_ID = uuid.UUID("44444444-4444-4444-4444-444444444444")
ALL_SKILLS_EMAIL = "any-user-caller@okta.com"


class _SkillCatalogResult:
    def __init__(self, names_or_ids):
        self._rows = [(v,) for v in names_or_ids]

    def all(self):
        return self._rows


class _UserIdResult:
    def __init__(self, user_id):
        self._user_id = user_id

    def scalar_one_or_none(self):
        return self._user_id

    def first(self):
        return (self._user_id,) if self._user_id is not None else None


class _SkillCatalogSession:
    """Just enough of AsyncSession for qualifying_skill_names_by_email/qualifying_skill_ids'
    any_user branch: a live skill catalog and a user_id lookup by email. No sra join is ever
    expected to run for min_role="any_user" — reaching one is itself the bug this guards."""

    def __init__(self, *, skill_names=(), user_id=ALL_SKILLS_USER_ID):
        self.skill_names = list(skill_names)
        self.user_id = user_id

    async def execute(self, stmt, params=None):
        sql, _ = render(stmt, params)
        if "FROM studio_user" in sql:
            return _UserIdResult(self.user_id)
        if "FROM skill" in sql and "JOIN studio_role_assignment" not in sql:
            return _SkillCatalogResult(self.skill_names)
        raise AssertionError(f"unexpected SQL for min_role=any_user: {sql[:160]}")


async def test_qualifying_skill_names_by_email_any_user_returns_every_skill_name():
    session = _SkillCatalogSession(skill_names=["Alpha", "Beta"])

    names = await rbac.qualifying_skill_names_by_email(session, ALL_SKILLS_EMAIL, "any_user")

    assert names == ["Alpha", "Beta"]


async def test_qualifying_skill_names_by_email_any_user_does_not_require_a_studio_user_row():
    """any_user grants access with no ownership/SME check, so it must not depend on the
    caller having ever signed in — unlike the scoped-role branch, which 404s on a missing
    studio_user row via scalar_one_or_none() returning None."""

    class _NoUserLookupSession(_SkillCatalogSession):
        async def execute(self, stmt, params=None):
            sql, _ = render(stmt, params)
            if "FROM studio_user" in sql:
                raise AssertionError("any_user must not resolve a user_id by email")
            return await super().execute(stmt, params)

    session = _NoUserLookupSession(skill_names=["Alpha"])

    names = await rbac.qualifying_skill_names_by_email(session, ALL_SKILLS_EMAIL, "any_user")

    assert names == ["Alpha"]


async def test_qualifying_skill_ids_any_user_returns_every_skill_id():
    session = _SkillCatalogSession(skill_names=[SKILL_A, SKILL_B])

    ids = await rbac.qualifying_skill_ids(session, ALL_SKILLS_USER_ID, "any_user")

    assert set(ids) == {SKILL_A, SKILL_B}


async def test_qualifying_skill_ids_owner_still_uses_the_scoped_role_join():
    """Only any_user takes the unscoped shortcut — owner/skill_sme still require a live
    studio_role_assignment grant, so this must reach the sra join, not the plain catalog."""

    class _ScopedRoleSession:
        def __init__(self):
            self.reached_sra_join = False

        async def execute(self, stmt, params=None):
            sql, params = render(stmt, params)
            if "JOIN studio_role_assignment" in sql:
                self.reached_sra_join = True
                return _SkillCatalogResult([])
            raise AssertionError(f"unexpected SQL: {sql[:160]}")

    session = _ScopedRoleSession()

    ids = await rbac.qualifying_skill_ids(session, ALL_SKILLS_USER_ID, "owner")

    assert session.reached_sra_join
    assert ids == []


@pytest.mark.parametrize(
    "assumed_role, min_role, expected_roles, expected_ids",
    [
        # An assumed owner is limited to the real user's own grants, so it takes the scoped
        # join. A real skill_sme grant must not qualify it, hence owner-only even for skill_sme.
        ("owner", "owner", ["owner"], [SKILL_A]),
        ("owner", "skill_sme", ["owner"], [SKILL_A]),
        # Strict simulations never read real grants: a bare rank comparison.
        ("skill_sme", "skill_sme", None, [SKILL_A, SKILL_B]),
        ("skill_sme", "owner", None, []),
    ],
)
async def test_qualifying_skill_ids_while_assuming(
    assumed_role, min_role, expected_roles, expected_ids
):
    class _Session:
        roles_asked = None

        async def execute(self, stmt, params=None):
            sql, bound = render(stmt, params)
            if "JOIN studio_role_assignment" in sql:
                self.roles_asked = bound.get("role")
                return _SkillCatalogResult([SKILL_A])
            if "FROM skill" in sql:
                return _SkillCatalogResult([SKILL_A, SKILL_B])
            raise AssertionError(f"unexpected SQL: {sql[:160]}")

    session = _Session()

    ids = await rbac.qualifying_skill_ids(
        session, ALL_SKILLS_USER_ID, min_role, assumed_role=assumed_role
    )

    assert session.roles_asked == expected_roles
    assert ids == expected_ids
