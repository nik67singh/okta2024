"""Tests for eval authorization — the derived-permission path (design R3).

Evals are the only entity whose permission is not stored: `eval_jobs` holds no owner rows, so
the right to act on an *existing* eval is read off its parent Expert Agents in
`eval_jobs.skill_ids`, via `require_eval_owner` for a path-param eval_id. Two things follow for
that path, and both are what this file exists to pin:

* The quantifier over that list is **ANY** (the Stage 0 decision) — owning one referenced
  Expert Agent is enough. An ALL-semantics regression is invisible in a single-skill test, so
  every ownership assertion here uses a multi-skill list where the caller owns exactly one.
* POST /run-routing is different: no eval exists yet, so there is no parent to read ownership
    off other than a body the caller controls. Its database policy evaluates scoped roles instead —
  owning *any* Expert Agent is enough to start a run, regardless of which skill_ids are named.

As in test_rbac_enforcement.py, the DB is faked by dispatching on SQL text rather than by
queueing returns in call order — the ordering assertions (existence before ownership) have to
be able to fail.
"""
import uuid
from collections import namedtuple
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import middleware.rbac as rbac
from database import get_db
from tests.sqlcapture import render

AUTH = {"Authorization": "Bearer test-token"}

EVAL_ID = "33333333-3333-3333-3333-333333333333"
# Two parents, and the caller owns only OWNED_SKILL. Anything that passes with ALL-semantics
# would have to own both, so these two constants are what make the ANY decision testable.
OWNED_SKILL = "11111111-1111-1111-1111-111111111111"
OTHER_SKILL = "44444444-4444-4444-4444-444444444444"
MISSING_SKILL = "55555555-5555-5555-5555-555555555555"

USER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
EMAIL = "builder@okta.com"
SUB = "00uBUILDER"
DATASET_ID = "66666666-6666-6666-6666-666666666666"


class FakeResult:
    def __init__(self, value=None, row=None, rows=()):
        self._value, self._row, self._rows = value, row, list(rows)

    def scalar(self):
        return self._value

    def one_or_none(self):
        return self._row

    def fetchall(self):
        return self._rows


# BTGAI-3248: require_policy()/get_policy() reads (min_role, filter_by_owner) as named
# attributes off the returned row (row.min_role), not by position — a plain tuple
# would satisfy `.one_or_none()` but not `.min_role`.
PolicyRow = namedtuple("PolicyRow", ["min_role", "filter_by_owner"])
_UAT_POLICY_ROW = PolicyRow(min_role="owner", filter_by_owner=False)
_ANY_USER_POLICY_ROW = PolicyRow(min_role="any_user", filter_by_owner=False)
_DEFAULT_POLICY = object()
_UAT_POLICIES = {
    ("chat", "use"): _ANY_USER_POLICY_ROW,
    ("eval_run", "run"): _UAT_POLICY_ROW,
    ("eval_run", "read"): _ANY_USER_POLICY_ROW,
    ("dataset", "upload"): _ANY_USER_POLICY_ROW,
    ("feedback", "read"): _UAT_POLICY_ROW,
}


class FakeSession:
    """Dispatches on SQL text so tests configure *state*, not call sequence.

    `owned` is the set of skill ids the caller owns; `job_skill_ids` is what the eval job
    names (None ⇒ no such job). Keeping those separate is the point — it lets a test assert
    ANY-semantics by making them overlap in exactly one element.
    """

    def __init__(
        self,
        *,
        identity=None,
        super_admin=False,
        owned=(),
        job_skill_ids=None,
        job_exists=True,
        policy_row=_DEFAULT_POLICY,
        has_skill_sme_grant=False,
    ):
        self.identity = identity
        self.super_admin = super_admin
        self.owned = set(owned)
        self.job_skill_ids = job_skill_ids
        self.job_exists = job_exists
        self.policy_row = policy_row
        # _has_any_skill_role(db, user_id, "skill_sme") — only consulted when a policy row's
        # min_role is 'skill_sme' (require_policy()'s third branch).
        self.has_skill_sme_grant = has_skill_sme_grant
        self.calls = []
        self.owns_any_args = []

    async def execute(self, stmt, params=None):
        sql, params = render(stmt, params)

        if "FROM studio_user" in sql:
            self.calls.append("identity")
            return FakeResult(row=self.identity)
        if "FROM studio_role_assignment" in sql and "entity_type IS NULL" in sql:
            self.calls.append("global_role")
            return FakeResult(value=1 if self.super_admin else None)
        if "FROM studio_role_assignment" in sql and "= ANY (CAST(" in sql:
            self.calls.append("owns_any")
            asked = params["entity_ids"]
            # asyncpg requires a list here, not a "{a,b}" literal — it infers the param type
            # from the CAST and raises DataError on a str. Asserting the shape keeps this fake
            # from quietly accepting something the real driver would reject.
            assert isinstance(asked, list), f"entity_ids must be a list, got {type(asked)}"
            # The bind is a uuid[], so the elements are UUIDs; the owned set is spelled as
            # strings.
            asked = [str(u) for u in asked]
            self.owns_any_args.append(asked)
            return FakeResult(value=1 if (set(asked) & self.owned) else None)
        if "FROM studio_role_assignment" in sql and "entity_id" not in sql:
            self.calls.append("qualifying_role")
            roles = params.get("role") or []
            if isinstance(roles, str):
                roles = [roles]
            has_role = ("owner" in roles and bool(self.owned)) or (
                "skill_sme" in roles and self.has_skill_sme_grant
            )
            return FakeResult(value=1 if has_role else None)
        if "FROM eval_jobs" in sql:
            self.calls.append("eval_job")
            if not self.job_exists:
                return FakeResult(row=None)
            return FakeResult(row=(self.job_skill_ids,))
        if "INSERT INTO studio_datasets" in sql:
            # The BTGAI-3313 per-dataset lock acquire. These tests are about the RBAC gate
            # on POST /run-routing, not lock contention, so the fake always reports the lock
            # as successfully acquired (a row back from RETURNING).
            self.calls.append("acquire_lock")
            return FakeResult(row=(params["dataset_id"],))
        if "FROM studio_rbac_policy" in sql:
            self.calls.append("policy")
            row = self.policy_row
            if row is _DEFAULT_POLICY:
                row = _UAT_POLICIES.get(
                    (str(params.get("resource")), str(params.get("action")))
                )
            return FakeResult(row=row)
        if "FROM skill " in sql and "source_skill_id IS NOT NULL" in sql:
            # The counterpart lookup (BTGAI-3472) reads clone rows for the requested pool. It is
            # not an ownership check, and these pools contain no clones.
            self.calls.append("counterparts")
            return FakeResult(rows=())
        # Deliberately NO branch for `SELECT ... FROM skill`. These guards decide ownership
        # without a per-skill existence query, so reintroducing one lands here and fails the
        # request loudly rather than passing quietly with a stubbed answer.
        raise AssertionError(f"unexpected SQL: {sql[:160]}")

    async def commit(self):
        pass

    async def rollback(self):
        pass


def make_client(session):
    """The real eval router, mounted standalone over a fake session.

    Uses eval_routes' own router rather than a hand-rolled app so the guards under test are
    the ones the app actually ships — including the router-level authentication floor, which
    a per-route test app would silently omit.
    """
    from fastapi import FastAPI

    import eval_routes

    app = FastAPI()
    app.include_router(eval_routes.router)

    async def _get_test_db():
        return session

    app.dependency_overrides[get_db] = _get_test_db
    # okta1_session: run-routing now requires it (the eval background job's
    # only channel to authenticate to the Okta One BFF) — harmless for every
    # other route under test here, which ignores cookies entirely.
    return TestClient(
        app,
        raise_server_exceptions=False,
        cookies={"okta1_session": "test-okta-one-session"},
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


def run_routing(client, skill_ids):
    return client.post(
        "/api/eval/run-routing",
        headers=AUTH,
        json={"skill_ids": skill_ids, "dataset_id": DATASET_ID},
    )


@contextmanager
def launch_stubbed():
    """Stub the eval_jobs INSERT and the background task, for run-routing happy paths.

    Both stubs are shaped to leave no un-awaited coroutines behind: the session's db.add must
    be synchronous (an AsyncMock would return a coroutine nobody awaits) and create_task has
    to close the `_run_eval_background` coroutine it is handed. Otherwise every allow-path
    test emits a RuntimeWarning, and real ones stop being noticeable.

    Yields (session_local, create_task) so a test can also assert they were NOT called.
    """
    db_stub = MagicMock()
    db_stub.commit = AsyncMock()
    db_stub.flush = AsyncMock()
    # execute() backs the BTGAI-3313 lock-acquire — awaited, .one_or_none() must return
    # something truthy so the route sees the lock as acquired. A bare MagicMock() return
    # isn't awaitable, so this needs to be an AsyncMock.
    db_stub.execute = AsyncMock(return_value=MagicMock(one_or_none=lambda: ("acquired",)))
    session_local = MagicMock()
    session_local.return_value.__aenter__ = AsyncMock(return_value=db_stub)
    session_local.return_value.__aexit__ = AsyncMock(return_value=False)

    def _discard(coro, *args, **kwargs):
        coro.close()
        return MagicMock()

    with patch("eval_routes.AsyncSessionLocal", session_local), patch(
        "eval_routes.asyncio.create_task", side_effect=_discard
    ) as create_task:
        yield session_local, create_task


# ── owns_any: the ANY quantifier and its JSONB input ─────────────────────────


async def test_owns_any_is_true_when_one_of_several_matches():
    """The Stage 0 decision, at the lowest level: ANY, not ALL."""
    session = active(owned={OWNED_SKILL})
    assert await rbac.owns_any(session, USER_ID, "skill", [OTHER_SKILL, OWNED_SKILL]) is True


async def test_owns_any_is_false_when_none_match():
    session = active(owned={OWNED_SKILL})
    assert await rbac.owns_any(session, USER_ID, "skill", [OTHER_SKILL]) is False


async def test_owns_any_uses_one_query_for_a_long_list():
    """Batched via = ANY(uuid[]) — not N round-trips, whatever the list length."""
    session = active(owned={OWNED_SKILL})
    many = [str(uuid.uuid4()) for _ in range(25)] + [OWNED_SKILL]
    assert await rbac.owns_any(session, USER_ID, "skill", many) is True
    assert session.calls.count("owns_any") == 1


async def test_owns_any_is_false_for_an_empty_list_without_querying():
    """Empty must not read as vacuous-true — an eval with no parent has no derivable owner."""
    session = active(owned={OWNED_SKILL})
    assert await rbac.owns_any(session, USER_ID, "skill", []) is False
    assert session.calls == []


@pytest.mark.parametrize("junk", [None, "not-a-list", 42, {"a": 1}])
async def test_owns_any_fails_closed_on_non_list_jsonb(junk):
    """skill_ids is JSONB with no CHECK constraint, so a malformed value is representable."""
    session = active(owned={OWNED_SKILL})
    assert await rbac.owns_any(session, USER_ID, "skill", junk) is False
    assert session.calls == []


async def test_owns_any_drops_non_uuid_elements_rather_than_failing_the_cast():
    """One bad element must not make a real owner read as a non-owner."""
    session = active(owned={OWNED_SKILL})
    assert (
        await rbac.owns_any(session, USER_ID, "skill", ["garbage", None, OWNED_SKILL])
        is True
    )
    # And the array handed to Postgres contains only the parseable id.
    assert session.owns_any_args == [[OWNED_SKILL]]


async def test_owns_any_is_false_when_every_element_is_unparseable():
    session = active(owned={OWNED_SKILL})
    assert await rbac.owns_any(session, USER_ID, "skill", ["garbage", ""]) is False
    assert session.calls == []


# ── eval_job_skill_ids: the None/[] distinction that separates 404 from 403 ───


async def test_eval_job_skill_ids_returns_none_for_a_missing_job():
    session = active(job_exists=False)
    assert await rbac.eval_job_skill_ids(session, EVAL_ID) is None


async def test_eval_job_skill_ids_returns_empty_list_for_a_parentless_job():
    """[] is NOT None: the job exists, so this is a 403, not a 404."""
    session = active(job_skill_ids=[])
    assert await rbac.eval_job_skill_ids(session, EVAL_ID) == []


async def test_eval_job_skill_ids_rejects_a_non_uuid_without_querying():
    """CAST('garbage' AS uuid) raises in Postgres — that would be a 500, not a 404."""
    session = active()
    assert await rbac.eval_job_skill_ids(session, "not-a-uuid") is None
    assert session.calls == []


# ── POST /cancel/{eval_id} — permission derived from the job's parents ────────


def test_cancel_allows_an_owner_of_one_parent_skill():
    session = active(owned={OWNED_SKILL}, job_skill_ids=[OTHER_SKILL, OWNED_SKILL])
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch(
        "eval_routes._get_eval_job", return_value=None
    ):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    # The guard passed; the 404 below comes from the handler's own lookup, which is patched
    # to "no job". What matters is that authorization did not reject it.
    assert resp.status_code == 404
    assert "owns_any" in session.calls


def test_cancel_forbids_a_non_owner():
    session = active(owned={OWNED_SKILL}, job_skill_ids=[OTHER_SKILL])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_cancel_404s_an_unknown_eval_before_asking_about_ownership():
    """404-before-403 (§5.3 step 4): a 403 here would confirm the eval_id is real."""
    session = active(owned={OWNED_SKILL}, job_exists=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NOT_FOUND"
    assert "owns_any" not in session.calls


def test_cancel_forbids_a_parentless_eval_job():
    """An eval naming no skill has no derivable owner ⇒ Super Admin only, and 403 not 404."""
    session = active(owned={OWNED_SKILL}, job_skill_ids=[])
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 403


def test_cancel_audits_a_parentless_job_distinctly(caplog):
    """The audit log has to tell a data problem apart from a permission one."""
    session = active(owned={OWNED_SKILL}, job_skill_ids=[])
    with caplog.at_level("WARNING", logger="middleware.rbac"), patch.object(
        rbac, "_extract_claims", return_value=claims()
    ):
        make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert any(r.msg.get("reason") == "no_parent_skill" for r in caplog.records)


def test_cancel_allows_a_super_admin_without_touching_the_job():
    session = active(super_admin=True, job_skill_ids=[OTHER_SKILL])
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch(
        "eval_routes._get_eval_job", return_value=None
    ):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 404  # handler's own lookup, as above
    assert "eval_job" not in session.calls
    assert "owns_any" not in session.calls


def _assumed(role):
    return rbac.Principal(
        user_id=USER_ID, email=EMAIL, is_super_admin=False, groups=[], assumed_role=role
    )


def test_cancel_allows_an_assumed_owner_for_an_eval_the_real_user_owns():
    session = active(owned={OWNED_SKILL}, job_skill_ids=[OTHER_SKILL, OWNED_SKILL])
    with patch.object(rbac, "resolve_principal", return_value=_assumed("owner")), patch(
        "eval_routes._get_eval_job", return_value=None
    ):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 404  # guard passed; handler's own lookup is patched to no job
    assert "owns_any" in session.calls


def test_cancel_forbids_an_assumed_owner_for_an_eval_the_real_user_does_not_own():
    session = active(owned={OWNED_SKILL}, job_skill_ids=[OTHER_SKILL])
    with patch.object(rbac, "resolve_principal", return_value=_assumed("owner")):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 403


@pytest.mark.parametrize("role", ["skill_sme", "any_user"])
def test_cancel_forbids_a_strictly_simulated_role_even_if_the_real_user_owns_a_parent(role):
    session = active(owned={OWNED_SKILL}, job_skill_ids=[OWNED_SKILL])
    with patch.object(rbac, "resolve_principal", return_value=_assumed(role)):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 403
    assert "owns_any" not in session.calls


@pytest.mark.parametrize(
    "role, expected",
    [
        ("owner", {"canCancel": True, "isOwner": True}),
        ("skill_sme", {"canCancel": False, "isOwner": False}),
        ("any_user", {"canCancel": False, "isOwner": False}),
    ],
)
async def test_eval_permissions_while_assuming(role, expected):
    session = active(owned={OWNED_SKILL})

    assert await rbac.eval_permissions(session, _assumed(role), [OWNED_SKILL]) == expected


def test_cancel_is_401_when_unauthenticated():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "NOT_AUTHENTICATED"


def test_cancel_is_401_for_a_deactivated_user():
    session = FakeSession(identity=(USER_ID, EMAIL, "deactivated"))
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "USER_DEACTIVATED"


# ── POST /run-routing — permission derived from the database policy ──────────


def test_run_routing_allows_a_skill_owner_naming_skills_they_dont_own():
    """The key semantic: ownership of ANY skill is enough, not ownership of a named one."""
    session = active(owned={OWNED_SKILL})
    with patch.object(rbac, "_extract_claims", return_value=claims()), launch_stubbed():
        resp = run_routing(make_client(session), [OTHER_SKILL, MISSING_SKILL])

    assert resp.status_code == 200
    assert resp.json()["status"] == "running"
    assert "qualifying_role" in session.calls
    assert "owns_any" not in session.calls


def test_run_routing_forbids_a_user_who_owns_no_skill():
    session = active(owned=set())
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = run_routing(make_client(session), [OTHER_SKILL])

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_run_routing_creates_no_eval_job_when_denied():
    """The check must precede the INSERT, or a denied caller litters eval_jobs."""
    session = active(owned=set())
    with patch.object(rbac, "_extract_claims", return_value=claims()), launch_stubbed() as (
        session_local,
        create_task,
    ):
        resp = run_routing(make_client(session), [OTHER_SKILL])

    assert resp.status_code == 403
    session_local.assert_not_called()
    create_task.assert_not_called()


def test_run_routing_query_count_does_not_grow_with_the_skill_list():
    """The guard's cost is bounded by "does this user own anything", not by list length."""
    session = active(owned={OWNED_SKILL})
    with patch.object(rbac, "_extract_claims", return_value=claims()), launch_stubbed():
        resp = run_routing(make_client(session), [OWNED_SKILL] * 40)

    assert resp.status_code == 200
    assert session.calls.count("qualifying_role") == 1


def test_run_routing_allows_a_super_admin_without_an_ownership_query():
    session = active(super_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()), launch_stubbed():
        resp = run_routing(make_client(session), [OTHER_SKILL])

    assert resp.status_code == 200
    assert "qualifying_role" not in session.calls


def test_run_routing_is_401_when_unauthenticated():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None), launch_stubbed() as (
        session_local,
        _,
    ):
        resp = run_routing(make_client(session), [OWNED_SKILL])

    assert resp.status_code == 401
    session_local.assert_not_called()


def test_run_routing_rejects_an_empty_skill_list_as_400_not_403():
    """A request that names nothing is malformed, not unauthorized."""
    session = active(owned={OWNED_SKILL})
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = run_routing(make_client(session), [])

    assert resp.status_code == 400


# ── LangSmith dataset mutations — Super-Admin-only, except policy-driven upload ──


def test_dataset_create_rejects_a_non_admin():
    session = active(owned={OWNED_SKILL})
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/datasets", headers=AUTH, json={"name": "ds", "description": ""}
        )

    assert resp.status_code == 403
    # Owning a skill is irrelevant here — datasets have no owner to derive from.
    assert "owns_any" not in session.calls


def test_dataset_upload_allows_an_authenticated_user_under_uat_policy():
    session = active(owned=set())
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/datasets/upload",
            headers=AUTH,
            files={"file": ("d.csv", b"input\nhi\n", "text/csv")},
            data={"name": "ds"},
        )

    assert resp.status_code != 403
    assert "qualifying_role" not in session.calls


def test_dataset_replace_rejects_a_non_admin():
    """The destructive one: mode=replace deletes every example in a shared dataset."""
    session = active(owned={OWNED_SKILL})
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(
            f"/api/eval/datasets/{DATASET_ID}/examples",
            headers=AUTH,
            files={"file": ("d.csv", b"input\nhi\n", "text/csv")},
            data={"mode": "replace"},
        )

    assert resp.status_code == 403


# ── reads: authenticated, but never owner-gated (§3.1 View & Use) ─────────────


def test_status_is_readable_by_a_non_owner():
    """UAT list/read routes must not hide evals from non-owners (§5.4)."""
    session = active(owned=set())
    job = {"eval_id": EVAL_ID, "status": "running", "skill_ids": [OTHER_SKILL]}
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch(
        "eval_routes._get_eval_job", return_value=job
    ):
        resp = make_client(session).get(f"/api/eval/status/{EVAL_ID}", headers=AUTH)

    assert resp.status_code == 200
    assert resp.json()["permissions"] == {"canCancel": False, "isOwner": False}


def test_status_annotates_an_owner_as_able_to_cancel():
    session = active(owned={OWNED_SKILL})
    job = {"eval_id": EVAL_ID, "status": "running", "skill_ids": [OTHER_SKILL, OWNED_SKILL]}
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch(
        "eval_routes._get_eval_job", return_value=job
    ):
        resp = make_client(session).get(f"/api/eval/status/{EVAL_ID}", headers=AUTH)

    assert resp.json()["permissions"] == {"canCancel": True, "isOwner": True}


def test_status_annotates_a_super_admin_who_owns_nothing():
    """canCancel comes from the role; isOwner stays honest about the grant."""
    session = active(super_admin=True, owned=set())
    job = {"eval_id": EVAL_ID, "status": "running", "skill_ids": [OTHER_SKILL]}
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch(
        "eval_routes._get_eval_job", return_value=job
    ):
        resp = make_client(session).get(f"/api/eval/status/{EVAL_ID}", headers=AUTH)

    assert resp.json()["permissions"] == {"canCancel": True, "isOwner": False}


def test_status_permissions_match_what_cancel_will_decide():
    """The annotation is presentation only, so it must not disagree with the guard."""
    session = active(owned={OWNED_SKILL}, job_skill_ids=[OTHER_SKILL])
    job = {"eval_id": EVAL_ID, "status": "running", "skill_ids": [OTHER_SKILL]}
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch(
        "eval_routes._get_eval_job", return_value=job
    ):
        client = make_client(session)
        annotated = client.get(f"/api/eval/status/{EVAL_ID}", headers=AUTH).json()
        enforced = client.post(f"/api/eval/cancel/{EVAL_ID}", headers=AUTH)

    assert annotated["permissions"]["canCancel"] is False
    assert enforced.status_code == 403


def test_reads_require_authentication_via_the_router_floor():
    """Nothing under /api/eval is anonymous — the floor is on the router, not per route."""
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).get("/api/eval/summary", headers=AUTH)

    assert resp.status_code == 401


# ── feedback/parse redacts by the caller's own identity, not the request body ──────────


def _feedback_payload():
    return {
        "result": {
            "rows": [
                {"message_id": "m1", "user_email": "someone@example.com", "helpful": True}
            ],
            "truncated": False,
        }
    }


def test_feedback_parse_requires_authentication():
    session = FakeSession()
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=_feedback_payload()
        )

    assert resp.status_code == 401


def test_feedback_parse_redacts_email_for_a_non_super_admin():
    session = active(owned={OWNED_SKILL})
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=_feedback_payload()
        )

    assert resp.status_code == 200
    body = resp.json()
    assert "user_email" not in body["rows"][0]
    assert body["scopedToSkills"] == []


def test_feedback_parse_keeps_email_for_a_super_admin():
    session = active(super_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=_feedback_payload()
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["rows"][0]["user_email"] == "someone@example.com"
    assert body["scopedToSkills"] is None


def test_feedback_parse_ignores_a_client_supplied_super_admin_claim():
    """A caller cannot widen its own redaction by lying in the request body — only the
    server-resolved Principal decides, mirroring the run-routing/cancel guards above."""
    session = active(owned={OWNED_SKILL})
    payload = _feedback_payload()
    payload["scoped_to_skills"] = ["not-actually-owned"]
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=payload
        )

    assert resp.status_code == 200
    assert "user_email" not in resp.json()["rows"][0]


def test_feedback_parse_drops_non_dict_rows_instead_of_500ing():
    """okta-one's payload is untyped (Any) by the time it reaches this route — a
    malformed entry must not crash row.pop()/rows[0].keys() below."""
    session = active(owned={OWNED_SKILL})
    payload = {
        "result": {
            "rows": [
                "not-a-row",
                {"message_id": "m1", "user_email": "someone@example.com"},
                None,
            ],
            "truncated": False,
        }
    }
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=payload
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 1
    assert body["rows"][0]["message_id"] == "m1"


# ── denials block and are logged ──────────────────────────────────────────────


def test_a_denied_run_routing_is_blocked_and_logged(caplog):
    session = active(owned=set())
    with caplog.at_level("WARNING", logger="middleware.rbac"), patch.object(
        rbac, "_extract_claims", return_value=claims()
    ):
        resp = run_routing(make_client(session), [OTHER_SKILL])

    assert resp.status_code == 403
    assert any(r.msg.get("decision") == "deny" for r in caplog.records)
    assert any(r.msg.get("reason") == "policy_role_required" for r in caplog.records)


# ── BTGAI-3248: environment-specific database policies ──────────────────────

_UAT_ROW = PolicyRow(min_role="owner", filter_by_owner=False)
_UAT_DATASET_ROW = PolicyRow(min_role="any_user", filter_by_owner=False)
_PROD_ROW = PolicyRow(min_role="super_admin", filter_by_owner=False)
_PROD_FEEDBACK_ROW = PolicyRow(min_role="skill_sme", filter_by_owner=True)


def test_run_routing_uat_policy_row_allows_an_owner():
    session = active(owned={OWNED_SKILL}, policy_row=_UAT_ROW)
    with patch.object(rbac, "_extract_claims", return_value=claims()), launch_stubbed():
        resp = run_routing(make_client(session), [OWNED_SKILL])

    assert resp.status_code == 200


def test_run_routing_prod_policy_row_blocks_the_same_owner():
    session = active(owned={OWNED_SKILL}, policy_row=_PROD_ROW)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = run_routing(make_client(session), [OWNED_SKILL])

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_run_routing_prod_policy_row_still_allows_a_super_admin():
    session = active(super_admin=True, policy_row=_PROD_ROW)
    with patch.object(rbac, "_extract_claims", return_value=claims()), launch_stubbed():
        resp = run_routing(make_client(session), [OTHER_SKILL])

    assert resp.status_code == 200


def test_dataset_upload_uat_policy_row_allows_any_authenticated_user():
    session = active(owned=set(), policy_row=_UAT_DATASET_ROW)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/datasets/upload",
            headers=AUTH,
            files={"file": ("d.csv", b"input\nhi\n", "text/csv")},
            data={"name": "ds"},
        )

    assert resp.status_code != 403


def test_dataset_upload_prod_policy_row_blocks_the_same_owner():
    session = active(owned={OWNED_SKILL}, policy_row=_PROD_ROW)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/datasets/upload",
            headers=AUTH,
            files={"file": ("d.csv", b"input\nhi\n", "text/csv")},
            data={"name": "ds"},
        )

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_feedback_parse_uat_row_is_unfiltered_regardless_of_ownership():
    """filter_by_owner=False in UAT: same behavior as today, no row-level scoping at all."""
    session = active(owned={OWNED_SKILL}, policy_row=_UAT_ROW)
    payload = _feedback_payload()
    payload["result"]["rows"][0]["skills_used"] = ["some-other-skill"]
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=payload
        )

    assert resp.status_code == 200
    assert len(resp.json()["rows"]) == 1


def test_feedback_parse_prod_row_filters_to_the_callers_owned_skills():
    """filter_by_owner=True in prod: rows for skills the caller does not own are dropped
    server-side, not merely relying on the browser's own pre-filtered query."""
    session = active(owned={OWNED_SKILL}, policy_row=_PROD_FEEDBACK_ROW)
    payload = {
        "result": {
            "rows": [
                {"message_id": "m1", "user_email": "a@x.com", "skills_used": ["Foo"]},
                {"message_id": "m2", "user_email": "b@x.com", "skills_used": ["Bar"]},
            ],
            "truncated": False,
        },
        # A non-super-admin's client-supplied claim must not widen what the server returns.
        "scoped_to_skills": ["Foo", "Bar"],
    }
    import eval_routes

    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        eval_routes, "qualifying_skill_names_by_email", AsyncMock(return_value=["Foo"])
    ):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=payload
        )

    assert resp.status_code == 200
    body = resp.json()
    assert [row["message_id"] for row in body["rows"]] == ["m1"]


def test_feedback_parse_prod_row_is_unfiltered_for_a_super_admin():
    session = active(super_admin=True, policy_row=_PROD_FEEDBACK_ROW)
    payload = {
        "result": {
            "rows": [
                {"message_id": "m1", "user_email": "a@x.com", "skills_used": ["Foo"]},
                {"message_id": "m2", "user_email": "b@x.com", "skills_used": ["Bar"]},
            ],
            "truncated": False,
        }
    }
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=payload
        )

    assert resp.status_code == 200
    assert len(resp.json()["rows"]) == 2


# ── skill_sme: a REAL third floor, not a no-op like owner/any_user ───────────
#
# Unlike every policy row above, min_role='skill_sme' is the first one that's an actual gate
# require_policy() enforces itself — /feedback/parse has no ownership guard of its own to
# defer to (see _feedback_read_policy's comment in eval_routes.py), so this row is what
# newly restricts a route that was previously open to any authenticated caller.

_SKILL_SME_FEEDBACK_ROW = PolicyRow(min_role="skill_sme", filter_by_owner=True)


def test_feedback_parse_skill_sme_row_blocks_a_caller_with_no_sme_grant():
    session = active(policy_row=_SKILL_SME_FEEDBACK_ROW, has_skill_sme_grant=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=_feedback_payload()
        )

    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "FORBIDDEN"


def test_feedback_parse_skill_sme_row_allows_a_caller_with_an_sme_grant():
    """Being an SME of any skill passes and scopes rows to qualifying assignments."""
    import eval_routes

    session = active(policy_row=_SKILL_SME_FEEDBACK_ROW, has_skill_sme_grant=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()), patch.object(
        eval_routes, "qualifying_skill_names_by_email", AsyncMock(return_value=["someskill"])
    ):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=_feedback_payload()
        )

    assert resp.status_code == 200


def test_feedback_parse_skill_sme_row_still_allows_a_super_admin_with_no_grant():
    session = active(super_admin=True, policy_row=_SKILL_SME_FEEDBACK_ROW, has_skill_sme_grant=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).post(
            "/api/eval/feedback/parse", headers=AUTH, json=_feedback_payload()
        )

    assert resp.status_code == 200
    assert "qualifying_role" not in session.calls


# ── coverage ─────────────────────────────────────────────────────────────────

# Every mutating eval route, with the guard it must carry. The router-level floor means an
# unguarded new route is authenticated rather than anonymous, which is a weaker failure than
# it used to be — but "any signed-in user may replace a shared dataset" is still a bug, so
# the stricter guards are asserted per route.
GUARDED_EVAL_ROUTES = {
    ("POST", "/api/eval/datasets"): "require_super_admin.",
    ("POST", "/api/eval/datasets/upload"): "require_policy.",
    ("PUT", "/api/eval/datasets/{dataset_id}/examples"): "require_super_admin.",
    ("POST", "/api/eval/cancel/{eval_id}"): "require_eval_owner.",
    ("POST", "/api/eval/run-routing"): "require_policy.",
    ("POST", "/api/eval/experiments/{eval_id}/rerun"): "require_policy.",
}


def _guard_qualnames(dependant):
    names = []
    for dep in dependant.dependencies:
        if dep.call is not None:
            names.append(getattr(dep.call, "__qualname__", ""))
        names.extend(_guard_qualnames(dep))
    return names


def _iter_api_routes(routes):
    """Yield every APIRoute reachable from `routes`, descending through included routers.

    Necessary because `app.routes` is NOT a flat list of the app's endpoints. Since FastAPI
    ~0.13x, `include_router` appends a single `_IncludedRouter` wrapper holding the original
    router rather than copying its routes up, so a naive walk of `main.app.routes` finds zero
    /api/eval routes and a coverage assertion over it would vacuously pass — which is exactly
    how this test first failed. requirements.txt pins only `fastapi>=0.115.0`, so both shapes
    are installable; descending handles either.

    The router-level `dependencies=[...]` still shows up on each route's own `dependant`,
    because APIRouter folds them in at decoration time — so the floor is visible here too.
    """
    for route in routes:
        included = getattr(route, "original_router", None)
        if included is not None:
            yield from _iter_api_routes(included.routes)
        elif getattr(route, "methods", None) and hasattr(route, "dependant"):
            yield route
        elif hasattr(route, "routes"):  # Mount / sub-application
            yield from _iter_api_routes(route.routes)


def test_mutating_eval_routes_carry_their_guard():
    import main

    found = {}
    for route in _iter_api_routes(main.app.routes):
        for method in route.methods:
            if (method, route.path) in GUARDED_EVAL_ROUTES:
                found[(method, route.path)] = _guard_qualnames(route.dependant)

    missing = set(GUARDED_EVAL_ROUTES) - set(found)
    assert not missing, f"routes not registered: {sorted(missing)}"

    wrong = {
        key: names
        for key, names in found.items()
        if not any(n.startswith(GUARDED_EVAL_ROUTES[key]) for n in names)
    }
    assert not wrong, f"routes missing their expected guard: {wrong}"


def test_every_eval_route_has_the_authentication_floor():
    """The default-deny property: a new route cannot ship anonymous by omission."""
    import main

    seen, unguarded = 0, []
    for route in _iter_api_routes(main.app.routes):
        if not route.path.startswith("/api/eval"):
            continue
        seen += 1
        names = _guard_qualnames(route.dependant)
        if not any(
            n.startswith(("require_authenticated.", "require_super_admin.", "require_eval_owner."))
            for n in names
        ):
            unguarded.append(f"{sorted(route.methods)} {route.path}")

    # Guard against the walk silently finding nothing and the assertion below passing for free.
    # 20 with BTGAI-3472's GET /datasets/{id}/expected-skills (guarded by the router-level
    # require_authenticated floor like its siblings). It was 19 as of BTGAI-3835's removal of POST /chat and GET /threads/{id}/messages (the
    # token-in-body/query routes the Test tab no longer called), on top of BTGAI-3294's
    # addition of GET /api/eval/feedback (serves the observability Feedback tab from
    # studio_feedback directly; guarded by _feedback_read_policy, a require_policy()
    # dependency) and BTGAI-3287's removal of POST /chat/parse and /threads/parse.
    assert seen == 20, f"expected 20 eval routes, walked {seen}"
    assert not unguarded, f"eval routes with no RBAC guard at all: {sorted(unguarded)}"
