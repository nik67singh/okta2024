"""Tests for the declarative `owners` list on POST /api/skills and PUT /api/skills/{id}.

The reconciliation helpers are exercised directly rather than through the routes. update_skill
calls Bedrock, LangSmith and the embedding store on the way past, and a fake standing in for all
of that would be asserting its own scaffolding; the owner logic is a pure function of the grant
tables, so it is tested as one. The route wiring gets its own narrow test at the bottom.

DB fakes dispatch on SQL text, as in test_rbac_entity_owners.py: state, not call order.

Three groups carry the weight:

* **grants before revokes.** Replacing the whole owner set the other way round revokes down to one
  holder and then trips the last-active-owner floor, refusing a request that ends with a perfectly
  good owner. Nothing but ordering prevents that, so it is pinned.
* **deactivated holders survive a round trip.** The read payload filters them out, so a UI doing
  GET -> edit -> PUT sends a list that omits them. Diffing against every live grant instead of the
  active ones would revoke them silently on an unrelated save. This is the only place that
  property is stated.
* **the authorization gate.** Appointing owners is the privileged sub-action of PUT
  /api/skills, so a non-owner must be refused even before considering what else the request
  edits.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException

import middleware.rbac as rbac
import skills.routes as skill_routes
from enums import StudioEntityType
from schemas import CreateSkillRequest, UpdateSkillRequest
from skills.routes import (
    _reconcile_skill_owners,
    _requested_owner_emails,
    _union_preserving_order,
)
from tests.sqlcapture import render

SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")

ALICE_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
BOB_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
CAROL_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")
GHOST_ID = uuid.UUID("99999999-9999-9999-9999-999999999999")

ALICE = "alice@okta.com"
BOB = "bob@okta.com"
CAROL = "carol@okta.com"
GHOST = "ghost@okta.com"

BY = ALICE_ID

_IDS_BY_EMAIL = {ALICE: ALICE_ID, BOB: BOB_ID, CAROL: CAROL_ID, GHOST: GHOST_ID}


def active(email, user_id=None):
    """A row as active_owners_by_entity returns it."""
    return SimpleNamespace(
        entity_id=SKILL_ID,
        user_id=user_id or _IDS_BY_EMAIL[email],
        email=email,
        display_name=email.split("@")[0].title(),
        status="active",
    )


class FakeResult:
    def __init__(self, *, rows=None, row=None, value=None, rowcount=1):
        self._rows, self._row, self._value = rows or [], row, value
        # grant_owner returns bool(rowcount) to say "newly granted". Defaults to 1 so a grant
        # reads as new; the reconcile paths never branch on it, but it must not be a Mock.
        self.rowcount = rowcount

    def all(self):
        return self._rows

    def one(self):
        assert self._row is not None, "one() called with no row configured"
        return self._row

    def scalar_one_or_none(self):
        return self._value


class FakeSession:
    """Serves the statements _reconcile_skill_owners issues, and records the writes.

    `current` is what active_owners_by_entity finds. `holders` is what revoke_entity_owner's
    FOR UPDATE read finds — configured separately so a test can put a DEACTIVATED holder in the
    grant table without it appearing in the active list, which is exactly the situation the
    round-trip test needs.
    """

    def __init__(
        self, *, current=None, holders=None, statuses=None, unknown_user=False, raced=None
    ):
        self.current = current if current is not None else []
        # User ids whose grant a concurrent request wins: the INSERT hits ON CONFLICT DO NOTHING
        # and affects no row, so grant_entity_owner reports False.
        self.raced = set(raced or [])
        # studio_user.status by user_id, for grant_entity_owner's target check.
        self.statuses = statuses or {}
        self.unknown_user = unknown_user

        # Live grants as revoke_entity_owner's FOR UPDATE read sees them, (user_id, status).
        # Seeded from the active list unless a test overrides it to include a deactivated holder.
        #
        # MUTATED by grants and revokes below, and that fidelity is required, not decoration:
        # everything here runs in ONE transaction, so a grant issued moments earlier is visible
        # to the floor's read. A fake that froze this set would report the last-active-owner floor
        # firing on a full swap — which is precisely the bug grant-before-revoke exists to avoid,
        # so the ordering test would "pass" against a fake that disagrees with Postgres.
        self.holders = (
            list(holders)
            if holders is not None
            else [(row.user_id, "active") for row in self.current]
        )

        self.granted, self.revoked, self.provisioned, self.sql = [], [], [], []
        self.rolled_back = 0

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)
        self.sql.append(sql)

        if "INSERT INTO studio_user" in sql:
            email = bound["email"]
            user_id = _IDS_BY_EMAIL.get(email, GHOST_ID)
            self.provisioned.append(email)
            return FakeResult(row=(user_id, self.statuses.get(user_id, "active"), True))

        if "INSERT INTO studio_role_assignment" in sql:
            if bound["user_id"] in self.raced:
                return FakeResult(rowcount=0)
            self.granted.append(bound["user_id"])
            # Visible to any later FOR UPDATE read — same transaction.
            self.holders.append((bound["user_id"], "active"))
            return FakeResult()

        if "UPDATE studio_role_assignment" in sql:
            self.revoked.append(bound["user_id"])
            self.holders = [h for h in self.holders if h[0] != bound["user_id"]]
            return FakeResult()

        if "FOR UPDATE" in sql:
            return FakeResult(rows=self.holders)

        # active_owners_by_entity joins studio_user under the alias `u`.
        if "u.status" in sql:
            return FakeResult(rows=self.current)

        # grant_entity_owner's target status check.
        if "studio_user.status" in sql:
            target = bound.get("user_id")
            return FakeResult(value=self.statuses.get(target, "active"))

        # revoke_entity_owner's "does this person exist at all" check.
        if "studio_user.user_id" in sql:
            return FakeResult(value=None if self.unknown_user else GHOST_ID)

        raise AssertionError(f"unexpected statement: {sql}")

    async def rollback(self):
        self.rolled_back += 1


async def reconcile(session, emails, *, granted_by=BY):
    await _reconcile_skill_owners(session, SKILL_ID, emails, granted_by=granted_by)


# ── normalising the request ──────────────────────────────────────────────────


def test_omitted_means_leave_owners_alone():
    assert _requested_owner_emails(None) is None
    assert _requested_owner_emails(UpdateSkillRequest().owners) is None


def test_an_empty_list_also_means_leave_owners_alone():
    """Not "revoke everyone": the only request that could empty the set is one the floor would
    refuse anyway, so reading a blank field that way makes an unrelated save destructive.
    """
    assert _requested_owner_emails([]) is None


def test_normalises_case_and_whitespace():
    assert _requested_owner_emails(["  Alice@Okta.com "]) == [ALICE]


def test_de_dupes():
    """So the result does not depend on grant idempotency to be correct."""
    assert _requested_owner_emails([ALICE, "ALICE@okta.com", BOB]) == [ALICE, BOB]


def test_rejects_a_value_that_is_not_an_email():
    with pytest.raises(HTTPException) as exc:
        _requested_owner_emails([ALICE, "not-an-email"])

    assert exc.value.status_code == 400
    assert exc.value.detail["code"] == "INVALID_EMAIL"


def test_the_field_exists_on_both_request_models():
    assert CreateSkillRequest(
        skill_name="s", skill_description="d", category_id="cat-1", owners=[ALICE]
    ).owners == [ALICE]
    assert UpdateSkillRequest(owners=[ALICE]).owners == [ALICE]


def test_old_clients_may_still_send_min_confidence():
    create = CreateSkillRequest(
        skill_name="s", skill_description="d", category_id="cat-1", min_confidence=0.9
    )
    update = UpdateSkillRequest(min_confidence=0.9)

    assert not hasattr(create, "min_confidence")
    assert not hasattr(update, "min_confidence")


# ── pinning the creator into a create request ───────────────────────────────


def test_union_adds_the_creator_when_the_list_forgets_them():
    assert _union_preserving_order([BOB], [ALICE]) == [BOB, ALICE]


def test_union_does_not_duplicate_a_creator_already_listed():
    assert _union_preserving_order([ALICE, BOB], [ALICE]) == [ALICE, BOB]


def test_union_normalises_the_creator_email():
    """Principal.email is lower-cased at the claims boundary (identity_from_claims) and stored
    that way, so this matches what active_owners_by_entity returns. A mixed-case creator email
    would otherwise miss the diff AND miss provision_user_by_email's ON CONFLICT (email),
    creating a second studio_user row for the same person.
    """
    assert _union_preserving_order([BOB], ["  Alice@OKTA.com "]) == [BOB, ALICE]


async def test_a_create_list_that_omits_its_author_keeps_them_as_owner():
    """The additive guarantee, at the level that enforces it.

    On create, grant_owner has already made alice (the creator) an owner in this transaction, so
    she is in the active set the diff reads. Unioning her in is what keeps her out of the revoke
    half — see the counterfactual below for what happens without it.
    """
    session = FakeSession(current=[active(ALICE)])
    await reconcile(session, _union_preserving_order([BOB], [ALICE]), granted_by=ALICE_ID)

    assert session.granted == [BOB_ID]
    assert session.revoked == [], "the creator was revoked by a list that merely omitted them"


async def test_without_the_union_a_create_list_would_hand_the_skill_away():
    """The counterfactual for the test above. Not a supported code path — it exists so the union
    at the create call site reads as load-bearing rather than decorative.
    """
    session = FakeSession(current=[active(ALICE)])
    await reconcile(session, [BOB], granted_by=ALICE_ID)

    assert session.revoked == [ALICE_ID]


# ── reconciliation ───────────────────────────────────────────────────────────


async def test_grants_the_owners_that_are_missing():
    session = FakeSession(current=[active(ALICE)])
    await reconcile(session, [ALICE, BOB])

    assert session.provisioned == [BOB]
    assert session.granted == [BOB_ID]
    assert session.revoked == []


async def test_revokes_the_active_owners_the_list_omits():
    session = FakeSession(current=[active(ALICE), active(BOB)])
    await reconcile(session, [ALICE])

    assert session.revoked == [BOB_ID]
    assert session.granted == []


async def test_an_unchanged_list_writes_nothing():
    session = FakeSession(current=[active(ALICE), active(BOB)])
    await reconcile(session, [BOB, ALICE])

    assert session.granted == []
    assert session.revoked == []
    assert session.provisioned == []


async def test_grants_run_before_revokes():
    """A full swap must not trip the last-owner floor.

    Replacing [alice, bob] with [carol] revoke-first would drop alice, leaving bob as the only
    active owner, and the floor would then refuse to remove him — 409 on a request that ends with
    carol owning the skill. Granting first means the floor only fires when nobody is left.
    """
    session = FakeSession(current=[active(ALICE), active(BOB)])
    await reconcile(session, [CAROL])

    grant_at = session.sql.index(
        next(s for s in session.sql if "INSERT INTO studio_role_assignment" in s)
    )
    revoke_at = session.sql.index(
        next(s for s in session.sql if "UPDATE studio_role_assignment" in s)
    )
    assert grant_at < revoke_at, "the swap revoked before granting — the floor will fire"
    assert session.granted == [CAROL_ID]
    assert session.revoked == [ALICE_ID, BOB_ID]


async def test_revoking_first_would_have_tripped_the_floor():
    """The executable half of the test above: the rejected ordering, run against the same fake.

    Revoking [alice, bob] down before granting carol leaves bob as the only active owner, and the
    floor then refuses to remove him — 409 on a request that would have ended with carol owning
    the skill. This is what granting first buys, and it is asserted rather than described so the
    ordering cannot be "tidied" on the belief that it does not matter.
    """
    session = FakeSession(current=[active(ALICE), active(BOB)])
    skill = str(SKILL_ID)

    await rbac.revoke_entity_owner(session, ALICE_ID, StudioEntityType.Skill, skill, BY)
    with pytest.raises(rbac.LastOwner):
        await rbac.revoke_entity_owner(session, BOB_ID, StudioEntityType.Skill, skill, BY)


async def test_records_who_granted_and_revoked():
    session = FakeSession(current=[active(ALICE), active(BOB)])
    await reconcile(session, [CAROL], granted_by=ALICE_ID)

    grant = next(s for s in session.sql if "INSERT INTO studio_role_assignment" in s)
    revoke = next(s for s in session.sql if "UPDATE studio_role_assignment" in s)
    assert "granted_by" in grant
    assert "revoked_by" in revoke


async def test_an_owner_may_renounce_their_own_ownership():
    """Consistent with the rbac DELETE route, which has no CannotRevokeSelf: renouncing one
    entity strands nothing, and the floor already stops it emptying.
    """
    session = FakeSession(current=[active(ALICE), active(BOB)])
    await reconcile(session, [BOB], granted_by=ALICE_ID)

    assert session.revoked == [ALICE_ID]


# ── the round-trip footgun ───────────────────────────────────────────────────


async def test_a_deactivated_holder_is_neither_revoked_nor_re_granted():
    """The silent-data-loss path, spelled out.

    Bob holds a live grant but his account is deactivated, so the read payload omits him. A UI
    doing GET -> edit -> PUT therefore sends [alice] — a list that does not mention him. Diffing
    against every live grant would read that as "remove bob" and revoke him on a save that had
    nothing to do with owners. Only the ACTIVE set is reconciled, so his grant is untouched.
    """
    session = FakeSession(
        current=[active(ALICE)],
        holders=[(ALICE_ID, "active"), (BOB_ID, "deactivated")],
    )
    await reconcile(session, [ALICE])

    assert session.revoked == []
    assert session.granted == []


async def test_naming_a_deactivated_user_is_refused_rather_than_silently_skipped():
    session = FakeSession(current=[active(ALICE)], statuses={BOB_ID: "deactivated"})

    with pytest.raises(HTTPException) as exc:
        await reconcile(session, [ALICE, BOB])

    assert exc.value.status_code == 400
    assert exc.value.detail["code"] == "TARGET_DEACTIVATED"


async def test_rolls_back_the_provisioning_of_a_rejected_grant():
    """Otherwise a bare studio_user row is left behind for a grant that never happened."""
    session = FakeSession(current=[active(ALICE)], statuses={BOB_ID: "deactivated"})

    with pytest.raises(HTTPException):
        await reconcile(session, [ALICE, BOB])

    assert session.rolled_back == 1


# ── the floor ────────────────────────────────────────────────────────────────


async def test_emptying_the_owner_set_is_refused_with_409():
    """That LastOwner becomes a 409 here, not that the floor itself works.

    The floor is middleware/rbac.py's and is tested against real holder arithmetic in
    test_rbac_entity_owners.py, so it is stubbed out rather than re-derived. What this file owns is
    the mapping: an unmapped LastOwner would surface from update_skill as a 500.
    """
    session = FakeSession(current=[active(ALICE)], holders=[(ALICE_ID, "active")])

    with patch.object(skill_routes, "revoke_entity_owner", side_effect=rbac.LastOwner(str(ALICE_ID))):
        with pytest.raises(HTTPException) as exc:
            await reconcile(session, [CAROL])

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "LAST_OWNER"
    assert session.rolled_back == 1


async def test_a_concurrent_revoke_is_not_an_error():
    """The grant went away between the read and the write. That is the outcome we wanted."""
    session = FakeSession(current=[active(ALICE), active(BOB)])

    with patch.object(skill_routes, "revoke_entity_owner", side_effect=rbac.NotAnOwner(str(BOB_ID))):
        await reconcile(session, [ALICE])

    assert session.rolled_back == 0


# ── the strict authorization gate ────────────────────────────────────────────


def principal(user_id=ALICE_ID, email=ALICE, is_super_admin=False):
    return rbac.Principal(user_id=user_id, email=email, is_super_admin=is_super_admin, groups=[])


async def test_an_owner_may_change_owners():
    session = FakeSession()
    with patch.object(skill_routes, "principal_is_owner", return_value=True):
        assert await skill_routes._authorize_owner_change(session, principal(), SKILL_ID) == principal()


async def test_a_super_admin_may_change_owners_without_owning_the_skill():
    session = FakeSession()
    with patch.object(skill_routes, "principal_is_owner", return_value=False) as owned:
        await skill_routes._authorize_owner_change(session, principal(is_super_admin=True), SKILL_ID)

    assert not owned.called, "the super_admin bypass must short-circuit before the owner lookup"


async def test_a_non_owner_may_not_change_owners():
    """The whole point of the gate: appointing owners is never a near-miss, it is blocked."""
    session = FakeSession()
    with patch.object(skill_routes, "principal_is_owner", return_value=False):
        with pytest.raises(HTTPException) as exc:
            await skill_routes._authorize_owner_change(session, principal(), SKILL_ID)

    assert exc.value.status_code == 403
    assert exc.value.detail["code"] == "NOT_AN_OWNER"


async def test_an_assumed_role_may_not_change_owners_using_the_actors_real_grant():
    assumed = rbac.Principal(
        user_id=ALICE_ID,
        email=ALICE,
        is_super_admin=False,
        groups=[],
        assumed_role="skill_sme",
    )
    with patch.object(rbac, "is_owner", return_value=True) as real_ownership:
        with pytest.raises(HTTPException) as exc:
            await skill_routes._authorize_owner_change(FakeSession(), assumed, SKILL_ID)

    assert exc.value.status_code == 403
    assert exc.value.detail["code"] == "NOT_AN_OWNER"
    real_ownership.assert_not_called()


async def test_an_assumed_owner_may_change_owners_only_of_skills_the_real_user_owns():
    assumed = rbac.Principal(
        user_id=ALICE_ID, email=ALICE, is_super_admin=False, groups=[], assumed_role="owner"
    )
    with patch.object(rbac, "is_owner", return_value=True):
        assert await skill_routes._authorize_owner_change(FakeSession(), assumed, SKILL_ID) == assumed

    with patch.object(rbac, "is_owner", return_value=False):
        with pytest.raises(HTTPException) as exc:
            await skill_routes._authorize_owner_change(FakeSession(), assumed, SKILL_ID)

    assert exc.value.status_code == 403
    assert exc.value.detail["code"] == "NOT_AN_OWNER"


async def test_an_unauthenticated_caller_may_not_change_owners():
    """Defensive: the route guard already guarantees a real Principal reaches the handler."""
    with pytest.raises(HTTPException) as exc:
        await skill_routes._authorize_owner_change(FakeSession(), None, SKILL_ID)

    assert exc.value.status_code == 401


# ── route wiring ─────────────────────────────────────────────────────────────


class _SkillOnlySession(FakeSession):
    """Enough of a session for update_skill to reach the owner gate and no further."""

    def __init__(self):
        super().__init__()
        self.skill = SimpleNamespace(
            skill_id=SKILL_ID,
            skill_name="Password Reset",
            skill_description="d",
            status="draft",
            collection_id=None,
            collection_source=None,
            guardrail_config=None,
            escalation_rule=None,
            min_confidence=None,
            system_prompt_name=None,
        )

    async def execute(self, stmt, params=None):
        sql, _ = render(stmt, params)
        self.sql.append(sql)
        if "FROM skill" in sql or "FROM skills" in sql:
            return FakeResult(value=self.skill)
        return await super().execute(stmt, params)


async def test_update_skill_consults_the_gate_when_owners_are_sent():
    session = _SkillOnlySession()
    gate = HTTPException(status_code=418, detail="gate reached")

    with patch.object(skill_routes, "_authorize_owner_change", side_effect=gate) as spy, patch.object(
        skill_routes, "extract_user_email_from_jwt", return_value=ALICE
    ):
        with pytest.raises(HTTPException) as exc:
            await skill_routes.update_skill(
                str(SKILL_ID),
                UpdateSkillRequest(owners=[BOB]),
                db=session,
                authorization=None,
                principal=principal(),
            )

    assert exc.value.status_code == 418, "the owner gate was not reached"
    assert spy.called


async def test_update_skill_leaves_the_gate_alone_when_owners_are_absent():
    """An ordinary field edit must keep the soak posture — the gate is for owner changes only.

    Only `spy.called` is asserted. The handler is left to fail however it likes once past the
    gate: what this test claims is that the gate is not consulted, not that a no-owner update
    succeeds against a fake that does not implement embeddings or LangSmith.
    """
    session = _SkillOnlySession()

    with patch.object(skill_routes, "_authorize_owner_change") as spy, patch.object(
        skill_routes, "extract_user_email_from_jwt", return_value=ALICE
    ):
        try:
            await skill_routes.update_skill(
                str(SKILL_ID),
                UpdateSkillRequest(skill_description="edited"),
                db=session,
                authorization=None,
                principal=principal(),
            )
        except Exception:
            pass

    assert not spy.called


def test_the_put_route_still_demands_ownership():
    """The guard moved from `dependencies=[...]` to a parameter so the handler can read the
    Principal. That must not have downgraded it — pinned here as well as in
    test_rbac_enforcement.py, because this change is what would have caused the regression.

    Walks skill_routes.router.routes directly rather than main.app.routes: include_router wraps
    a router's routes in a single object holding `original_router` rather than splicing them
    into a flat list, so a naive scan of main.app.routes finds no skill routes at all — see the
    longer note on this in test_rbac_enforcement.py's _iter_api_routes.
    """
    route = next(
        r
        for r in skill_routes.router.routes
        if getattr(r, "path", None) == "/api/skills/{skill_id}"
        and "PUT" in (getattr(r, "methods", None) or set())
    )

    def qualnames(dependant):
        names = []
        for dep in dependant.dependencies:
            if dep.call is not None:
                names.append(getattr(dep.call, "__qualname__", ""))
            names.extend(qualnames(dep))
        return names

    assert any(n.startswith("require_policy.") for n in qualnames(route.dependant))


# ── what the reconcile reports, and the audit that follows the commit ────────


async def test_reports_the_owners_it_granted_and_revoked():
    session = FakeSession(current=[active(ALICE), active(BOB)])
    changes = await _reconcile_skill_owners(session, SKILL_ID, [ALICE, CAROL], granted_by=BY)

    assert changes.granted == [CAROL]
    assert changes.revoked == [BOB]


async def test_an_unchanged_list_reports_no_changes():
    session = FakeSession(current=[active(ALICE), active(BOB)])
    changes = await _reconcile_skill_owners(session, SKILL_ID, [BOB, ALICE], granted_by=BY)

    assert changes.granted == [] and changes.revoked == []


async def test_a_concurrent_revoke_is_not_reported_as_a_change():
    """It never happened as far as this request is concerned, so it must not be audited."""
    session = FakeSession(current=[active(ALICE), active(BOB)])

    with patch.object(skill_routes, "revoke_entity_owner", side_effect=rbac.NotAnOwner(str(BOB_ID))):
        changes = await _reconcile_skill_owners(session, SKILL_ID, [ALICE], granted_by=BY)

    assert changes.revoked == []


def test_each_owner_change_becomes_one_rbac_audit_event():
    changes = skill_routes.OwnerChanges(granted=[CAROL], revoked=[BOB])
    with patch.object(skill_routes, "audit") as audit_mock:
        skill_routes._audit_owner_changes(ALICE, SKILL_ID, changes)

    calls = [(c.args, c.kwargs) for c in audit_mock.call_args_list]
    assert [args for args, _ in calls] == [
        ("entity_owner.grant", ALICE),
        ("entity_owner.revoke", ALICE),
    ]
    grant_kwargs, revoke_kwargs = calls[0][1], calls[1][1]
    assert grant_kwargs["grantee_email"] == CAROL
    assert revoke_kwargs["grantee_email"] == BOB
    for kwargs in (grant_kwargs, revoke_kwargs):
        assert kwargs["target_type"] == "skill"
        assert kwargs["target_id"] == str(SKILL_ID)
        assert kwargs["rbac_audit"] is True


def test_no_changes_means_no_audit_events():
    with patch.object(skill_routes, "audit") as audit_mock:
        skill_routes._audit_owner_changes(
            ALICE, SKILL_ID, skill_routes.OwnerChanges(granted=[], revoked=[])
        )

    audit_mock.assert_not_called()


async def test_a_grant_lost_to_a_concurrent_request_is_not_reported():
    """grant_entity_owner returns False when another request inserted the row first. This
    request then changed nothing, so it must not claim (or audit) having granted it."""
    session = FakeSession(current=[active(ALICE)], raced=[CAROL_ID])
    changes = await _reconcile_skill_owners(
        session, SKILL_ID, [ALICE, BOB, CAROL], granted_by=BY
    )

    assert changes.granted == [BOB]
    assert session.granted == [BOB_ID]
