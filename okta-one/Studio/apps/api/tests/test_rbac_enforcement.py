"""Tests for Studio authoring authorization — principal resolution and the decision order.

The DB is faked by dispatching on the SQL text rather than by queueing return values in call
order (see FakeSession). Ordering-based mocks would make these tests pass for the wrong
reason: the single most important assertion here is that the existence check happens BEFORE
the ownership check, and a mock keyed on call order bakes that ordering into the fixture
instead of testing it.

The SQL itself — the casts, the enum comparisons, ON CONFLICT on the partial index — was
verified against live Postgres 16 through asyncpg; these tests cover the logic on top.
"""
import uuid
from unittest.mock import patch

import pytest
import structlog
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

import middleware.rbac as rbac
from database import get_db
from enums import StudioEntityType
from middleware.rbac import Principal
from tests.sqlcapture import render

AUTH = {"Authorization": "Bearer test-token"}
SKILL_ID = "11111111-1111-1111-1111-111111111111"
USER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
EMAIL = "builder@okta.com"
SUB = "00uBUILDER"


class FakeResult:
    def __init__(self, value=None, row=None, rowcount=0):
        self._value, self._row = value, row
        # Real SQLAlchemy Results always carry one; grant_owner reads it to distinguish a fresh
        # grant from one ON CONFLICT skipped. Defaults to 0 because the only INSERT these tests
        # drive is the create path, whose return value nothing checks.
        self.rowcount = rowcount

    def scalar(self):
        return self._value

    def one_or_none(self):
        return self._row


class FakeSession:
    """Dispatches on SQL text so tests configure *state*, not call sequence."""

    def __init__(
        self,
        *,
        identity=None,
        super_admin=False,
        active_assumption=None,
        exists=True,
        owner=False,
    ):
        self.identity = identity          # (user_id, email, status) or None
        self.super_admin = super_admin
        self.active_assumption = active_assumption
        self.exists = exists
        self.owner = owner
        self.grants = []                  # INSERTs into studio_role_assignment
        self.calls = []                   # ordered log of what was queried

    async def execute(self, stmt, params=None):
        sql, params = render(stmt, params)
        if "FROM studio_role_assumption" in sql:
            self.calls.append("active_assumption")
            return FakeResult(row=self.active_assumption)
        if "INSERT INTO studio_role_assumption" in sql:
            self.calls.append("start_assumption")
            return FakeResult()
        if "INSERT INTO studio_role_assignment" in sql:
            self.calls.append("grant")
            self.grants.append(params)
            return FakeResult()
        if "FROM studio_user" in sql:
            self.calls.append("identity")
            return FakeResult(row=self.identity)
        if "FROM studio_role_assignment" in sql and "entity_type IS NULL" in sql:
            self.calls.append("global_role")
            return FakeResult(value=1 if self.super_admin else None)
        # The role is a bound parameter now, not a literal in the SQL, so this reads the bind.
        if "FROM studio_role_assignment" in sql and params.get("role") == "owner":
            self.calls.append("is_owner")
            return FakeResult(value=1 if self.owner else None)
        if "FROM skill" in sql:
            self.calls.append("exists")
            return FakeResult(value=1 if self.exists else None)
        raise AssertionError(f"unexpected SQL: {sql[:160]}")

    async def commit(self):
        pass

    async def rollback(self):
        pass


OTHER_SKILL_ID = "33333333-3333-3333-3333-333333333333"


class EntityGrantSession:
    """Answers has_qualifying_entity_role from a set of live (role, entity) grants."""

    def __init__(self, *, scoped_roles, entity_ids):
        self.scoped_roles = set(scoped_roles)
        self.entity_ids = {str(entity_id) for entity_id in entity_ids}

    async def execute(self, stmt, params=None):
        sql, params = render(stmt, params)
        assert "FROM studio_role_assignment" in sql, sql[:160]
        roles = params.get("role") or []
        entity_id = params.get("entity_id")
        matches = entity_id is None or str(entity_id) in self.entity_ids
        return FakeResult(value=1 if self.scoped_roles.intersection(roles) and matches else None)


class AnySkillGrantSession(FakeSession):
    """FakeSession plus _has_any_skill_role, keyed on the role bound into the query."""

    def __init__(self, *, roles, **kwargs):
        super().__init__(super_admin=True, **kwargs)
        self.roles = set(roles)

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)
        if (
            "FROM studio_role_assignment" in sql
            and "entity_type IS NULL" not in sql
            and "entity_id" not in bound
        ):
            self.calls.append("any_skill_role")
            return FakeResult(value=1 if bound.get("role") in self.roles else None)
        return await super().execute(stmt, params)


def make_client(session, *, guard=None):
    """Minimal app exposing the real guards over a fake session.

    Both call sites pass StudioEntityType.Skill rather than "skill" so the harness binds the
    guard the way main.py does — an enum member, which reaches the audit fields and the 404/403
    detail messages the guard builds by interpolation.
    """
    guard = guard or rbac.require_owner(StudioEntityType.Skill, "skill_id")
    app = FastAPI()

    @app.put("/api/skills/{skill_id}", dependencies=[Depends(guard)])
    async def _edit(skill_id: str):
        return {"ok": True, "skill_id": skill_id}

    @app.post("/api/skills")
    async def _create(
        principal: Principal = Depends(rbac.require_authenticated()),
        db=Depends(get_db),
    ):
        if principal is not None:
            await rbac.grant_owner(db, principal.user_id, StudioEntityType.Skill, SKILL_ID)
        return {"ok": True}

    async def _get_test_db():
        return session

    app.dependency_overrides[get_db] = _get_test_db
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def clear_cache():
    rbac._user_cache.clear()
    yield
    rbac._user_cache.clear()


def claims(sub=SUB, email=EMAIL):
    return {"sub": sub, "email": email}


# ── principal resolution ─────────────────────────────────────────────────────


async def test_resolves_by_sub_without_provisioning():
    session = FakeSession(identity=(USER_ID, EMAIL, "active"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        principal = await rbac.resolve_principal(session, "Bearer t")

    assert principal == Principal(user_id=USER_ID, email=EMAIL, is_super_admin=False, groups=[])
    assert "identity" in session.calls
    assert "grant" not in session.calls  # resolution must not provision when the row exists


async def test_resolved_user_is_bound_into_the_log_context():
    structlog.contextvars.clear_contextvars()
    session = FakeSession(identity=(USER_ID, EMAIL, "active"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        await rbac.resolve_principal(session, "Bearer t")

    assert structlog.contextvars.get_contextvars()["user_id"] == str(USER_ID)
    structlog.contextvars.clear_contextvars()


async def test_deactivated_user_is_still_bound_into_the_log_context():
    structlog.contextvars.clear_contextvars()
    session = FakeSession(identity=(USER_ID, EMAIL, "deactivated"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        with pytest.raises(rbac.Deactivated):
            await rbac.resolve_principal(session, "Bearer t")

    assert structlog.contextvars.get_contextvars()["user_id"] == str(USER_ID)
    structlog.contextvars.clear_contextvars()


async def test_scalar_groups_claim_is_coerced_to_empty():
    """A `groups` claim that is not a list must not reach Principal as a string.

    `is_udp_rag_admin` tests `UDP_RAG_ADMIN_GROUP in principal.groups`, which on a string is
    a substring test — a group named "udp-rag-test-admins-readonly" would satisfy the group
    half of the Test-RAG gate (BTGAI-2787). Coercing here is the only place that can prevent
    it, since Principal is how groups reach every group predicate.
    """
    session = FakeSession(identity=(USER_ID, EMAIL, "active"))
    scalar = {"sub": SUB, "email": EMAIL, "groups": "udp-rag-test-admins-readonly"}
    with patch.object(rbac, "_extract_claims", return_value=scalar):
        principal = await rbac.resolve_principal(session, "Bearer t")

    assert principal.groups == []
    assert rbac.is_udp_rag_admin(principal) is False


async def test_sub_miss_falls_back_to_provisioning():
    """A row with user_sub IS NULL (e.g. a created_by backfill) must still resolve."""
    session = FakeSession(identity=None)
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "provision_user", return_value=(USER_ID, "active", False)
    ) as provision:
        principal = await rbac.resolve_principal(session, "Bearer t")

    provision.assert_awaited_once()
    assert principal.user_id == USER_ID


async def test_cache_hit_skips_identity_query_but_not_the_role_query():
    """Identity is cached; roles never are — a fresh grant must be visible immediately."""
    rbac.set_cached_user(SUB, USER_ID, EMAIL, "active")
    session = FakeSession(identity=None)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        await rbac.resolve_principal(session, "Bearer t")

    assert "identity" not in session.calls
    assert "global_role" in session.calls


async def test_deactivated_user_raises():
    session = FakeSession(identity=(USER_ID, EMAIL, "deactivated"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        with pytest.raises(rbac.Deactivated):
            await rbac.resolve_principal(session, "Bearer t")


async def test_super_admin_comes_from_a_live_global_grant():
    """The only source of Super Admin is a global row in studio_role_assignment."""
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), super_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        principal = await rbac.resolve_principal(session, "Bearer t")

    assert principal.is_super_admin is True
    assert "global_role" in session.calls


async def test_unverified_token_resolves_to_none():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        assert await rbac.resolve_principal(session, "Bearer bad") is None


async def test_active_assumption_replaces_the_effective_principal():
    """Strict simulation: the real actor's identity never changes, only the effective rank."""
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    expires_at = assumed_at + rbac.timedelta(hours=1)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("skill_sme", assumed_at, expires_at),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        principal = await rbac.resolve_principal(session, "Bearer t")

    assert principal.user_id == USER_ID
    assert principal.email == EMAIL
    assert principal.groups == []
    assert principal.assumed_role == "skill_sme"
    assert principal.is_assuming_role is True
    # skill_sme is not super_admin, so the effective flag follows the assumed role, not the
    # caller's real (super_admin) grant.
    assert principal.is_super_admin is False
    assert principal.actor_is_super_admin is True


async def test_assuming_owner_role_is_never_an_effective_super_admin():
    """An assumption is never a super admin, or the real grant would bypass the per-entity
    ownership checks the assumed owner is meant to be held to."""
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    expires_at = assumed_at + rbac.timedelta(hours=1)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("owner", assumed_at, expires_at),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        principal = await rbac.resolve_principal(session, "Bearer t")

    assert principal.user_id == USER_ID
    assert principal.assumed_role == "owner"
    assert principal.is_assuming_role is True
    assert principal.is_super_admin is False
    assert principal.actor_is_super_admin is True


async def test_starting_a_super_admin_assumption_is_rejected():
    """super_admin would bypass every per-entity check, so it is not an assumable role."""
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), super_admin=True)
    with pytest.raises(rbac.CannotAssumeRole):
        await rbac.start_role_assumption(session, USER_ID, "super_admin")

    assert "start_assumption" not in session.calls


@pytest.mark.parametrize("role", ["owner", "skill_sme", "any_user"])
async def test_the_assumable_roles_can_be_started(role):
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), super_admin=True)
    started, _expires_at = await rbac.start_role_assumption(session, USER_ID, role)

    assert started == role
    assert "start_assumption" in session.calls


def test_assumed_user_is_denied_by_effective_super_admin_guard():
    """A skill_sme simulation must not satisfy require_super_admin."""
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("skill_sme", assumed_at, assumed_at + rbac.timedelta(hours=1)),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session, guard=rbac.require_super_admin()).put(
            f"/api/skills/{SKILL_ID}", headers=AUTH
        )

    assert response.status_code == 403


def test_assumed_user_can_use_actor_only_assumption_guard():
    """Even mid-simulation, the caller can still call the guard that lets them end it."""
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("skill_sme", assumed_at, assumed_at + rbac.timedelta(hours=1)),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session, guard=rbac.require_assumption_actor()).put(
            f"/api/skills/{SKILL_ID}", headers=AUTH
        )

    assert response.status_code == 200


def test_assumption_feature_is_disabled_outside_dev_and_uat():
    with patch.object(rbac.config, "ENVIRONMENT", "prod"), patch.object(
        rbac, "flags"
    ) as feature_flags:
        assert rbac.assume_role_enabled() is False
    feature_flags.assert_not_called()


@pytest.mark.parametrize("environment", ["development", "local", ""])
def test_local_override_enables_assumption_outside_deployed_tiers(environment):
    """No AppConfig agent runs locally, so the flag is never consulted there."""
    with patch.object(rbac.config, "ENVIRONMENT", environment), patch.object(
        rbac.config, "STUDIO_ASSUME_ROLE_LOCAL", True
    ), patch.object(rbac, "flags") as feature_flags:
        assert rbac.assume_role_enabled() is True
    feature_flags.assert_not_called()


def test_assumption_is_off_locally_without_the_override():
    with patch.object(rbac.config, "ENVIRONMENT", "development"), patch.object(
        rbac.config, "STUDIO_ASSUME_ROLE_LOCAL", False
    ), patch.object(rbac, "flags") as feature_flags:
        assert rbac.assume_role_enabled() is False
    feature_flags.assert_not_called()


def test_local_override_cannot_enable_assumption_in_prod():
    with patch.object(rbac.config, "ENVIRONMENT", "prod"), patch.object(
        rbac.config, "STUDIO_ASSUME_ROLE_LOCAL", True
    ), patch.object(rbac, "flags") as feature_flags:
        assert rbac.assume_role_enabled() is False
    feature_flags.assert_not_called()


@pytest.mark.parametrize("environment", ["dev", "uat"])
def test_local_override_does_not_bypass_the_flag_on_dev_and_uat(environment):
    with patch.object(rbac.config, "ENVIRONMENT", environment), patch.object(
        rbac.config, "STUDIO_ASSUME_ROLE_LOCAL", True
    ), patch.object(rbac, "flags") as feature_flags:
        feature_flags.return_value.is_enabled.return_value = False
        assert rbac.assume_role_enabled() is False
    feature_flags.return_value.is_enabled.assert_called_once_with(
        "studio_assume_role_enabled", default=False
    )


# ── strict simulation: suppression of real grants ───────────────────────────


def test_assumed_skill_sme_is_denied_ownership_even_of_an_entity_they_really_own():
    """A simulated role never owns a specific entity — real ownership is ignored outright."""
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("skill_sme", assumed_at, assumed_at + rbac.timedelta(hours=1)),
        exists=True,
        owner=True,
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)

    assert response.status_code == 403
    # Real ownership is never even queried while a role is being simulated.
    assert "is_owner" not in session.calls
    assert "exists" not in session.calls


async def test_principal_is_owner_suppresses_real_grants_while_assuming():
    principal = rbac.Principal(
        user_id=USER_ID,
        email=EMAIL,
        is_super_admin=False,
        groups=[],
        assumed_role="skill_sme",
    )
    with patch.object(rbac, "is_owner", return_value=True) as real_ownership:
        assert await rbac.principal_is_owner(None, principal, "skill", SKILL_ID) is False

    real_ownership.assert_not_called()


def test_assumed_owner_is_denied_ownership_of_a_skill_they_do_not_own():
    """The reported bug: an assumed owner must not edit skills the real user does not own."""
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("owner", assumed_at, assumed_at + rbac.timedelta(hours=1)),
        exists=True,
        owner=False,
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)

    assert response.status_code == 403
    assert "is_owner" in session.calls


def test_assumed_owner_may_act_on_a_skill_the_real_user_owns():
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("owner", assumed_at, assumed_at + rbac.timedelta(hours=1)),
        exists=True,
        owner=True,
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)

    assert response.status_code == 200


def test_assumed_owner_gets_404_not_403_for_a_missing_skill():
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("owner", assumed_at, assumed_at + rbac.timedelta(hours=1)),
        exists=False,
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)

    assert response.status_code == 404


def test_assumed_owner_is_denied_by_effective_super_admin_guard():
    """The real super_admin grant must not leak through an assumed owner."""
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("owner", assumed_at, assumed_at + rbac.timedelta(hours=1)),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session, guard=rbac.require_super_admin()).put(
            f"/api/skills/{SKILL_ID}", headers=AUTH
        )

    assert response.status_code == 403


async def test_principal_is_owner_for_an_assumed_owner_follows_real_ownership():
    principal = rbac.Principal(
        user_id=USER_ID, email=EMAIL, is_super_admin=False, groups=[], assumed_role="owner"
    )
    with patch.object(rbac, "is_owner", return_value=True) as real_ownership:
        assert await rbac.principal_is_owner(None, principal, "skill", SKILL_ID) is True
    real_ownership.assert_awaited_once_with(None, USER_ID, "skill", SKILL_ID)

    with patch.object(rbac, "is_owner", return_value=False):
        assert await rbac.principal_is_owner(None, principal, "skill", SKILL_ID) is False


@pytest.mark.parametrize("has_owner_grant, expected_status", [(True, 200), (False, 403)])
def test_assumed_owner_passes_require_any_skill_owner_only_with_a_real_owner_grant(
    has_owner_grant, expected_status
):
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = AnySkillGrantSession(
        identity=(USER_ID, EMAIL, "active"),
        active_assumption=("owner", assumed_at, assumed_at + rbac.timedelta(hours=1)),
        roles={"owner"} if has_owner_grant else set(),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session, guard=rbac.require_any_skill_owner()).put(
            f"/api/skills/{SKILL_ID}", headers=AUTH
        )

    assert response.status_code == expected_status


@pytest.mark.parametrize(
    "roles, expected_status",
    [({"owner"}, 200), ({"skill_sme"}, 403), (set(), 403)],
)
def test_assumed_owner_passes_require_any_skill_sme_only_with_a_real_owner_grant(
    roles, expected_status
):
    """A real skill_sme grant does not widen the assumed owner role."""
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = AnySkillGrantSession(
        identity=(USER_ID, EMAIL, "active"),
        active_assumption=("owner", assumed_at, assumed_at + rbac.timedelta(hours=1)),
        roles=roles,
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session, guard=rbac.require_any_skill_sme()).put(
            f"/api/skills/{SKILL_ID}", headers=AUTH
        )

    assert response.status_code == expected_status


def test_assumed_skill_sme_passes_require_any_skill_sme():
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("skill_sme", assumed_at, assumed_at + rbac.timedelta(hours=1)),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session, guard=rbac.require_any_skill_sme()).put(
            f"/api/skills/{SKILL_ID}", headers=AUTH
        )

    assert response.status_code == 200


def test_assumed_skill_sme_fails_require_any_skill_owner():
    """skill_sme ranks below owner, so it must not satisfy the owner-of-any-skill guard."""
    assumed_at = rbac.datetime(2026, 9, 26, tzinfo=rbac.timezone.utc)
    session = FakeSession(
        identity=(USER_ID, EMAIL, "active"),
        super_admin=True,
        active_assumption=("skill_sme", assumed_at, assumed_at + rbac.timedelta(hours=1)),
    )
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        rbac, "assume_role_enabled", return_value=True
    ):
        response = make_client(session, guard=rbac.require_any_skill_owner()).put(
            f"/api/skills/{SKILL_ID}", headers=AUTH
        )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "assumed_role, min_role, expected",
    [
        ("any_user", "any_user", True),
        ("any_user", "skill_sme", False),
        ("skill_sme", "any_user", True),
        ("skill_sme", "skill_sme", True),
        ("skill_sme", "owner", False),
        ("skill_sme", "super_admin", False),
        ("any_user", "owner", False),
    ],
)
async def test_policy_allows_at_each_rank_boundary_while_assuming(
    assumed_role, min_role, expected
):
    """A simulated skill_sme / any_user is a bare rank comparison — never a fall-through to
    real grants."""
    principal = rbac.Principal(
        user_id=USER_ID,
        email=EMAIL,
        is_super_admin=False,
        groups=[],
        assumed_role=assumed_role,
    )
    # `db` is never touched on this path — the assuming-role branch short-circuits before any
    # query, which is the entire point of the suppression.
    assert await rbac.policy_allows(None, principal, min_role) is expected


@pytest.mark.parametrize(
    "min_role, scoped_roles, owns_entity, expected",
    [
        # Never a bare rank pass: an assumed owner needs a real grant on the entity.
        ("owner", {"owner"}, True, True),
        ("owner", {"owner"}, False, False),
        ("owner", set(), True, False),
        ("skill_sme", {"owner"}, True, True),
        ("skill_sme", {"owner"}, False, False),
        # A real skill_sme grant must not widen what the owner role reaches.
        ("skill_sme", {"skill_sme"}, True, False),
        ("owner", {"skill_sme"}, True, False),
        ("any_user", set(), False, True),
        ("super_admin", {"owner"}, True, False),
    ],
)
async def test_policy_allows_an_assumed_owner_only_through_the_real_per_entity_grant(
    min_role, scoped_roles, owns_entity, expected
):
    entity_id = SKILL_ID if owns_entity else OTHER_SKILL_ID
    session = EntityGrantSession(scoped_roles=scoped_roles, entity_ids={SKILL_ID})
    principal = rbac.Principal(
        user_id=USER_ID, email=EMAIL, is_super_admin=False, groups=[], assumed_role="owner"
    )

    allowed = await rbac.policy_allows(
        session, principal, min_role, entity_type=StudioEntityType.Skill, entity_id=entity_id
    )

    assert allowed is expected


def _unfiltered_owner_policy_client(session, principal):
    """An app whose only route is guarded by an unfiltered skill:edit policy (min owner)."""
    app = FastAPI()
    policy = rbac.require_policy(
        rbac.StudioRbacResource.Skill,
        rbac.StudioRbacAction.Edit,
        entity_type=StudioEntityType.Skill,
        path_param="skill_id",
    )

    @app.put("/skills/{skill_id}")
    async def edit(skill_id: str, _: Principal = Depends(policy)):
        return {"ok": True}

    async def _get_test_db():
        yield session

    app.dependency_overrides[get_db] = _get_test_db
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    "target, expected_status",
    [(SKILL_ID, 200), (OTHER_SKILL_ID, 403)],
)
def test_assumed_owner_is_scoped_to_the_target_even_under_an_unfiltered_policy(
    target, expected_status
):
    """Owning skill A must not authorize editing skill B when filter_by_owner is off."""
    session = EntityGrantSession(scoped_roles={"owner"}, entity_ids={SKILL_ID})
    principal = Principal(
        user_id=USER_ID, email=EMAIL, is_super_admin=False, groups=[], assumed_role="owner"
    )
    policy_row = type("Row", (), {"min_role": "owner", "filter_by_owner": False})()

    async def _principal(*_args, **_kwargs):
        return principal

    async def _policy(*_args, **_kwargs):
        return policy_row

    with patch.object(rbac, "_principal_or_deny", _principal), patch.object(
        rbac, "get_policy", _policy
    ):
        response = _unfiltered_owner_policy_client(session, principal).put(
            f"/skills/{target}"
        )

    assert response.status_code == expected_status


# ── decision order ───────────────────────────────────────────────────────────


def test_owner_is_allowed():
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), exists=True, owner=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)
    assert resp.status_code == 200


def test_non_owner_is_forbidden():
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), exists=True, owner=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_missing_entity_is_404_not_403_for_a_non_owner():
    """The ordering assertion: a 403 on a nonexistent id would confirm the id is real."""
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), exists=False, owner=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)

    assert resp.status_code == 404
    # and the ownership question was never asked
    assert "is_owner" not in session.calls


@pytest.mark.parametrize(
    "session_kw, needle",
    [
        ({"exists": False, "owner": False}, f"No such skill: {SKILL_ID}"),
        ({"exists": True, "owner": False}, "not an owner of this skill"),
    ],
)
def test_the_denial_message_names_the_entity_type_as_a_bare_label(session_kw, needle):
    """Guards against the enum leaking its class name into a message a person reads.

    The guard builds these by interpolating the entity_type it was bound with, and main.py now
    binds StudioEntityType.Skill. Under Python 3.11's mixin-enum __format__ that would render
    "No such StudioEntityType.Skill", which is why the enum overrides __str__ — this is the
    end-to-end half of the check in tests/test_studio_enums.py.
    """
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), **session_kw)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)

    assert needle in resp.json()["detail"]["message"]
    assert "StudioEntityType" not in resp.json()["detail"]["message"]


def test_super_admin_bypasses_existence_and_ownership():
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), super_admin=True, owner=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)

    assert resp.status_code == 200
    assert session.calls.count("exists") == 0
    assert "is_owner" not in session.calls


def test_unauthenticated_is_401():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "NOT_AUTHENTICATED"


def test_deactivated_is_401_at_the_route():
    session = FakeSession(identity=(USER_ID, EMAIL, "deactivated"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "USER_DEACTIVATED"


def test_non_uuid_path_param_is_404_not_500():
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), owner=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put("/api/skills/not-a-uuid", headers=AUTH)
    assert resp.status_code == 404


# ── require_super_admin ──────────────────────────────────────────────────────


def test_super_admin_route_rejects_a_mere_owner():
    """A dedicated Super-Admin guard does not accept scoped ownership."""
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), owner=True, super_admin=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        client = make_client(session, guard=rbac.require_super_admin())
        resp = client.put(f"/api/skills/{SKILL_ID}", headers=AUTH)

    assert resp.status_code == 403
    assert "is_owner" not in session.calls


def test_super_admin_route_allows_super_admin():
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), super_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        client = make_client(session, guard=rbac.require_super_admin())
        resp = client.put(f"/api/skills/{SKILL_ID}", headers=AUTH)
    assert resp.status_code == 200


def test_a_denial_is_logged_and_blocks(caplog):
    session = FakeSession(identity=(USER_ID, EMAIL, "active"), exists=True, owner=False)
    with caplog.at_level("WARNING", logger="middleware.rbac"), patch.object(
        rbac, "_extract_claims", return_value=claims()
    ):
        resp = make_client(session).put(f"/api/skills/{SKILL_ID}", headers=AUTH)

    assert resp.status_code == 403
    assert any(r.msg.get("decision") == "deny" for r in caplog.records)
    assert any(r.msg.get("reason") == "not_owner" for r in caplog.records)


# ── create writes the owner row ──────────────────────────────────────────────


def test_create_grants_ownership_to_the_creator():
    session = FakeSession(identity=(USER_ID, EMAIL, "active"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post("/api/skills", headers=AUTH)

    assert resp.status_code == 200
    assert len(session.grants) == 1
    grant = session.grants[0]
    # Typed columns, so the binds are UUID objects rather than the strings the hand-written
    # casts took.
    assert grant["user_id"] == USER_ID
    assert grant["entity_type"] == "skill"
    assert str(grant["entity_id"]) == SKILL_ID
    # Self-attributed on the create path. grant_owner takes an explicit granted_by for the
    # co-ownership routes, and it must keep defaulting to the creator here — there is no system
    # principal to name instead, and granted_by is NOT NULL.
    assert grant["granted_by"] == USER_ID


def test_create_is_rejected_when_unauthenticated():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).post("/api/skills", headers=AUTH)

    assert resp.status_code == 401
    assert session.grants == []


# ── coverage ─────────────────────────────────────────────────────────────────
#
# The whole Expert Agent surface, by path prefix. Discovered from the app rather than listed,
# which is the point: an allowlist only catches routes someone remembered to add to it, so a
# new route would ship open and this file would stay green. Enumerating the namespace instead
# means a route is guarded or the build fails.
#
# Both prefixes are needed. The UI calls this surface `expert-agents` and the backend calls it
# `skills`; the Next.js proxy renames one to the other, EXCEPT for the two standalone
# convert-escalation-rules routes, which keep `/api/expert-agents` on the backend too.
_SKILL_ROUTE_PREFIXES = ("/api/skills", "/api/expert-agents")

# Mutations of one named Expert Agent. They must use either the dynamic skill-edit policy or
# a stronger dedicated guard, never only the router's authentication floor.
OWNER_SCOPED_SKILL_ROUTES = {
    ("PUT", "/api/skills/{skill_id}"),
    ("DELETE", "/api/skills/{skill_id}"),
    ("POST", "/api/skills/{skill_id}/tools"),
    ("DELETE", "/api/skills/{skill_id}/tools/{tool_id}"),
    ("POST", "/api/skills/{skill_id}/convert-escalation-rules/stream"),
    # Reads one named Expert Agent in full — description, utterances, tools, bindings —
    # and copies it into a new skill the caller then owns. Gated on the SOURCE, so
    # cloning is exactly as privileged as editing the thing being cloned.
    ("POST", "/api/skills/{skill_id}/clone"),
}

# Routes under the Expert Agent prefixes that deliberately carry NO RBAC guard, so the
# coverage assertion below skips them. This is a subtraction from the discovered namespace,
# not a positive list of what to check: a route is guarded, or named here with a reason, or
# the build fails. A NEW unguarded route still fails, which is the property that matters.
#
# Nothing here reads or writes another user's Expert Agent by id. The two `{skill_id}` reads
# are the exception worth stating: they resolve one named entity, but the surface is read-only
# and the UI lists the same rows to every signed-in user anyway, so ownership would gate
# nothing that `GET /api/skills` does not already return.
_RBAC_EXEMPT_SKILL_ROUTES = {
    # The category taxonomy is shared, global, and not owned by anyone.
    ("GET", "/api/skills/categories"),
    # Bedrock-backed authoring helpers. These write no rows — they take the caller's draft
    # text or upload and hand back generated content, so there is no entity to own. They do
    # spend model budget, which is an argument for the identity floor rather than for
    # ownership; that is tracked separately and is not what this assertion is for.
    ("POST", "/api/skills/compare"),
    ("POST", "/api/skills/extract-pdf"),
    ("POST", "/api/skills/parse-document"),
    ("POST", "/api/skills/generate"),
    ("POST", "/api/skills/generate-prompt"),
    ("POST", "/api/skills/generate-prompt/stream"),
    ("GET", "/api/skills/generate-utterances"),
    ("POST", "/api/skills/generate-utterances"),
    ("POST", "/api/skills/generate-utterances/stream"),
    # Stateless rule conversion. The owner-scoped sibling that mutates a named agent is
    # `/api/skills/{skill_id}/convert-escalation-rules/stream`, pinned above.
    ("POST", "/api/expert-agents/convert-escalation-rules/stream"),
    # Design-time similarity check against every OTHER skill's embeddings. Writes no rows —
    # optional skill_id in the body only excludes a skill's own rows from the comparison, it
    # is not a lookup of an owned entity — and the skills being compared against are read via
    # the same unfiltered collection as `GET /api/skills`, so there is nothing to own here.
    ("POST", "/api/skills/check-collisions"),
}

_GUARD_FACTORIES = (
    "require_owner.",
    "require_policy.",
    "require_super_admin.",
    "require_authenticated.",
)

# Ownership, or the role that bypasses it. Deliberately excludes require_authenticated.
_OWNER_OR_STRONGER = ("require_owner.", "require_policy.", "require_super_admin.")

# HEAD and OPTIONS are added by Starlette, not declared by us, and carry no dependencies.
_IGNORED_METHODS = frozenset({"HEAD", "OPTIONS"})


def _guard_qualnames(dependant):
    """Every dependency callable in the tree, by qualname."""
    names = []
    for dep in dependant.dependencies:
        if dep.call is not None:
            names.append(getattr(dep.call, "__qualname__", ""))
        names.extend(_guard_qualnames(dep))
    return names


def _iter_api_routes(routes):
    """Yield every APIRoute reachable from `routes`, descending through included routers.

    Necessary because `app.routes` is NOT a flat list of the app's endpoints:
    `include_router` appends a single wrapper holding the original router rather than
    copying its routes up, so a naive walk of `main.app.routes` finds zero skill routes
    (they're registered via `app.include_router(skills_router)`) and this coverage
    assertion would vacuously pass. Same helper as test_rbac_evals.py's `_iter_api_routes`.
    """
    for route in routes:
        included = getattr(route, "original_router", None)
        if included is not None:
            yield from _iter_api_routes(included.routes)
        elif getattr(route, "methods", None) and hasattr(route, "dependant"):
            yield route
        elif hasattr(route, "routes"):  # Mount / sub-application
            yield from _iter_api_routes(route.routes)


def _skill_routes():
    """Every registered (method, path) under the Expert Agent prefixes, with its guard names."""
    import main

    found = {}
    for route in _iter_api_routes(main.app.routes):
        path, methods = getattr(route, "path", None), getattr(route, "methods", None)
        if not path or not methods:
            continue
        if not path.startswith(_SKILL_ROUTE_PREFIXES):
            continue
        for method in methods:
            if method in _IGNORED_METHODS:
                continue
            found[(method, path)] = _guard_qualnames(route.dependant)
    return found


def test_skill_routes_are_guarded():
    """Guards are attached per-route, so nothing structural stops a new route shipping open.

    This test is that backstop: add ANY route under /api/skills or /api/expert-agents without
    an RBAC guard and it fails here, without needing to be registered anywhere first. The
    routes that need no guard are subtracted by name via `_RBAC_EXEMPT_SKILL_ROUTES`, so
    exempting one is a deliberate edit to this file rather than a silent default.
    """
    found = _skill_routes()
    # A prefix typo (or a rename of the namespace) would make every assertion below vacuous.
    assert found, f"no routes discovered under {_SKILL_ROUTE_PREFIXES} — check the prefixes"

    unguarded = {
        key
        for key, names in found.items()
        if key not in _RBAC_EXEMPT_SKILL_ROUTES
        and not any(n.startswith(_GUARD_FACTORIES) for n in names)
    }
    assert not unguarded, f"routes carry no RBAC guard: {sorted(unguarded)}"


def test_rbac_exemptions_are_still_real_routes():
    """A stale exemption is a silent hole: it would excuse a route that no longer exists.

    Renaming or deleting an exempt route leaves an entry here matching nothing, and the next
    route to take that path inherits the exemption without anyone deciding to grant it.
    """
    found = _skill_routes()

    stale = _RBAC_EXEMPT_SKILL_ROUTES - set(found)
    assert not stale, (
        f"exempt routes are not registered — drop them from _RBAC_EXEMPT_SKILL_ROUTES: {sorted(stale)}"
    )

    # An exemption and an owner-scoped pin are contradictory claims about the same route.
    assert not (_RBAC_EXEMPT_SKILL_ROUTES & OWNER_SCOPED_SKILL_ROUTES), (
        "routes are both exempt and pinned as owner-scoped: "
        f"{sorted(_RBAC_EXEMPT_SKILL_ROUTES & OWNER_SCOPED_SKILL_ROUTES)}"
    )


def test_owner_scoped_skill_routes_require_more_than_authentication():
    """The per-entity mutations must demand ownership, not just a signed-in caller."""
    found = _skill_routes()

    missing = OWNER_SCOPED_SKILL_ROUTES - set(found)
    assert not missing, f"routes not registered: {sorted(missing)}"

    downgraded = {
        key
        for key in OWNER_SCOPED_SKILL_ROUTES
        if not any(n.startswith(_OWNER_OR_STRONGER) for n in found[key])
    }
    assert not downgraded, (
        "routes accept any authenticated caller but mutate one named Expert Agent: "
        f"{sorted(downgraded)}"
    )


def test_legacy_category_creation_requires_super_admin():
    guards = _skill_routes()[("POST", "/api/skills/categories")]

    assert any(name.startswith("require_super_admin.") for name in guards)


# ── coverage: tools ──────────────────────────────────────────────────────────
#
# Tools have no owner concept — require_super_admin's docstring names this surface directly
# as Super-Admin-only. Same discover-from-the-app approach as the Expert Agent coverage above,
# so a new tools route ships open only if it's also added to _RBAC_EXEMPT_TOOL_ROUTES.
_TOOL_ROUTE_PREFIX = "/api/tools"

_RBAC_EXEMPT_TOOL_ROUTES = {
    # Reads. No mutation, and the collection is not owner-filtered.
    ("GET", "/api/tools"),
    ("GET", "/api/tools/healthcheck"),
    # Calls the caller-supplied MCP server's tools/list endpoint and hands back what it says.
    # Writes no row of ours, so there is nothing here for Super-Admin-only to gate.
    ("POST", "/api/tools/discover"),
}


def _tool_routes():
    """Every registered (method, path) under /api/tools, with its guard names."""
    import main

    found = {}
    for route in _iter_api_routes(main.app.routes):
        path, methods = getattr(route, "path", None), getattr(route, "methods", None)
        if not path or not methods:
            continue
        if not path.startswith(_TOOL_ROUTE_PREFIX):
            continue
        for method in methods:
            if method in _IGNORED_METHODS:
                continue
            found[(method, path)] = _guard_qualnames(route.dependant)
    return found


def test_tool_routes_are_guarded():
    """Every mutating /api/tools route must be Super-Admin-only, or named as an exemption."""
    found = _tool_routes()
    assert found, f"no routes discovered under {_TOOL_ROUTE_PREFIX} — check the prefix"

    unguarded = {
        key
        for key, names in found.items()
        if key not in _RBAC_EXEMPT_TOOL_ROUTES
        and not any(n.startswith("require_super_admin.") for n in names)
    }
    assert not unguarded, f"routes carry no Super-Admin guard: {sorted(unguarded)}"


def test_tool_exemptions_are_still_real_routes():
    """A stale exemption is a silent hole: it would excuse a route that no longer exists."""
    stale = _RBAC_EXEMPT_TOOL_ROUTES - set(_tool_routes())
    assert not stale, (
        f"exempt routes are not registered — drop them from _RBAC_EXEMPT_TOOL_ROUTES: {sorted(stale)}"
    )


# ── coverage: collections ────────────────────────────────────────────────────
#
# Collections have no owner concept either: reads sit behind the router's identity floor
# (require_authenticated), and every mutation is Super-Admin-only — same split as tools above.
# Discovered from the app, so a new route under either prefix is caught here whether or not
# anyone remembers to add it to GUARDED_COLLECTION_ROUTES.
_COLLECTION_ROUTE_PREFIXES = ("/api/collections", "/api/datatypemappings")

GUARDED_COLLECTION_ROUTES = {
    ("POST", "/api/collections"): "require_super_admin.",
    ("PATCH", "/api/collections/{collection_id}"): "require_super_admin.",
    ("DELETE", "/api/collections/{collection_id}"): "require_super_admin.",
}


def _collection_routes():
    """Every registered (method, path) under the collection prefixes, with its guard names."""
    import main

    found = {}
    for route in _iter_api_routes(main.app.routes):
        path, methods = getattr(route, "path", None), getattr(route, "methods", None)
        if not path or not methods:
            continue
        if not path.startswith(_COLLECTION_ROUTE_PREFIXES):
            continue
        for method in methods:
            if method in _IGNORED_METHODS:
                continue
            found[(method, path)] = _guard_qualnames(route.dependant)
    return found


def test_every_collection_route_has_the_authentication_floor():
    """The default-deny property: a new route cannot ship anonymous by omission."""
    found = _collection_routes()
    # A prefix typo (or a rename of the namespace) would make every assertion below vacuous.
    assert found, f"no routes discovered under {_COLLECTION_ROUTE_PREFIXES} — check the prefixes"

    unguarded = {
        key
        for key, names in found.items()
        if not any(n.startswith(_GUARD_FACTORIES) for n in names)
    }
    assert not unguarded, f"collection routes carry no RBAC guard at all: {sorted(unguarded)}"


def test_mutating_collection_routes_require_super_admin():
    """Collections have no owner concept, so every mutation must be Super-Admin-only.

    Swapping in the bare identity floor here would leave the route "guarded" and let any
    signed-in user create/edit/delete a shared collection — a plausible-looking downgrade in
    review, which is exactly why it gets its own assertion rather than folding into the
    default-deny check above.
    """
    found = _collection_routes()

    missing = set(GUARDED_COLLECTION_ROUTES) - set(found)
    assert not missing, f"routes not registered: {sorted(missing)}"

    downgraded = {
        key
        for key in GUARDED_COLLECTION_ROUTES
        if not any(n.startswith("require_super_admin.") for n in found[key])
    }
    assert not downgraded, (
        f"routes accept less than Super-Admin but mutate a collection: {sorted(downgraded)}"
    )


def test_collection_reads_keep_the_identity_floor_not_just_any_guard():
    """The reads must still require a real caller, not merely 'some dependency ran'."""
    found = _collection_routes()
    reads = set(found) - set(GUARDED_COLLECTION_ROUTES)
    assert reads, "expected at least one read route under the collection prefixes"

    unauthenticated = {
        key
        for key in reads
        if not any(n.startswith("require_authenticated.") for n in found[key])
    }
    assert not unauthenticated, f"read routes lost the identity floor: {sorted(unauthenticated)}"


# ── coverage: langgraph deployments / proxy ─────────────────────────────────
#
# BTGAI-2375: list_deployments and langgraph_proxy carried no auth dependency at all, so an
# anonymous caller could enumerate deployment ids and then drive the proxy against them —
# which attaches the platform's own LANGCHAIN_API_KEY on the caller's behalf (confused
# deputy). Neither route names a per-user entity, so require_authenticated is the right
# floor, same as the collection reads above; there is no owner or super-admin concept here.
_LANGGRAPH_ROUTE_PREFIXES = ("/api/config/deployments", "/api/langgraph")


def _langgraph_routes():
    """Every registered (method, path) under the langgraph prefixes, with its guard names."""
    import main

    found = {}
    for route in _iter_api_routes(main.app.routes):
        path, methods = getattr(route, "path", None), getattr(route, "methods", None)
        if not path or not methods:
            continue
        if not path.startswith(_LANGGRAPH_ROUTE_PREFIXES):
            continue
        for method in methods:
            if method in _IGNORED_METHODS:
                continue
            found[(method, path)] = _guard_qualnames(route.dependant)
    return found


def test_langgraph_routes_require_authentication():
    """Both list_deployments and the langgraph_proxy catch-all must sit behind a real identity.

    Discovered from the app rather than listed, so a new route under either prefix — e.g. a
    future method added to the proxy's api_route — is caught here whether or not anyone
    remembers to guard it.
    """
    found = _langgraph_routes()
    assert found, f"no routes discovered under {_LANGGRAPH_ROUTE_PREFIXES} — check the prefixes"

    unguarded = {
        key
        for key, names in found.items()
        if not any(n.startswith(_GUARD_FACTORIES) for n in names)
    }
    assert not unguarded, f"langgraph routes carry no RBAC guard at all: {sorted(unguarded)}"
