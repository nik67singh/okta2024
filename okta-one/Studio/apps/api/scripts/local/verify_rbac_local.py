"""Local smoke test for RBAC identity provisioning against the local agent DB.

Exercises the real `middleware.rbac` code paths — real SQLAlchemy, real asyncpg, real Postgres —
so it covers the parts unit tests mock: the ON CONFLICT upsert, the `xmax = 0` created flag, the
user_sub unique-violation recovery, the FOR UPDATE locks in the last-admin and last-owner guards,
the `uuid[]` cast behind the /access ownership inventory, the untyped JSONB that eval permission
is read out of, and the fact that uq_sra_live_scoped is PARTIAL — which is the only reason
re-granting a revoked co-owner inserts a row rather than being swallowed by ON CONFLICT.

Needs no Okta token, which is the point: it tests the database layer without the JWT layer.

    cd Studio/apps/api
    .venv/bin/python scripts/local/verify_rbac_local.py

Assumes the local DB is up (docker container `okta-one-local-db`) and migration
202607310003 has been applied. Creates rows under a reserved @rbac-local-test.invalid
domain — plus one `skill` and one `eval_jobs` row marked with ENTITY_MARKER, since those tables
have no email column to scope by — and deletes all of them at the end, so it cannot collide with
real data. Exits non-zero on the first failed check.
"""
import asyncio
import json
import os
import sys
import uuid
from pathlib import Path

# Import the app package the same way the API does (repo-relative, not installed).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("USE_LOCAL_DB", "1")

from sqlalchemy import text  # noqa: E402

from database import AsyncSessionLocal, Skill, engine  # noqa: E402
from enums import StudioEntityType  # noqa: E402
from middleware.rbac import Identity, provision_user  # noqa: E402
import middleware.rbac as rbac  # noqa: E402

# database.py creates the engine with echo=True, which buries the check output in SQL logs.
# Set it after import, since the engine is built at module scope.
engine.echo = False

# .invalid is reserved by RFC 2606 and can never be a real mailbox.
DOMAIN = "rbac-local-test.invalid"
SUB = "00uLOCALTEST" + uuid.uuid4().hex[:8]
EMAIL = f"provisioning.check@{DOMAIN}"
EMAIL_RENAMED = f"provisioning.renamed@{DOMAIN}"
# The ownership inventory needs a real `skill` to filter against, and the eval permission check
# needs a real `eval_jobs` row naming it. Neither table has an email column to scope a cleanup
# by — so the seeded rows carry this marker instead.
ENTITY_MARKER = "rbac-local-test"

failures: list[str] = []


def check(label: str, passed: bool, detail: str = "") -> None:
    print(f"  {'PASS' if passed else 'FAIL'}  {label}{f'  [{detail}]' if detail else ''}")
    if not passed:
        failures.append(label)


async def cleanup(session) -> None:
    await session.execute(
        text("DELETE FROM studio_role_assignment WHERE user_id IN "
             "(SELECT user_id FROM studio_user WHERE email LIKE :d)"),
        {"d": f"%@{DOMAIN}"},
    )
    await session.execute(
        text("DELETE FROM studio_user WHERE email LIKE :d OR user_sub = :s"),
        {"d": f"%@{DOMAIN}", "s": SUB},
    )
    # Hard deletes, not the soft delete the app uses: a soft-deleted fixture would linger in
    # every later run of this script and in the local UI.
    await session.execute(
        text("DELETE FROM eval_jobs WHERE dataset_id = :m"), {"m": ENTITY_MARKER}
    )
    await session.execute(
        text("DELETE FROM skill WHERE skill_name LIKE :m"), {"m": f"{ENTITY_MARKER}-%"}
    )
    await session.commit()


async def main() -> int:
    async with AsyncSessionLocal() as session:
        # ── schema present? ──────────────────────────────────────────────
        print("\nSchema")
        tables = (
            await session.execute(
                text("SELECT count(*) FROM pg_tables WHERE tablename IN "
                     "('studio_user','studio_role_assignment')")
            )
        ).scalar()
        check("studio_user + studio_role_assignment exist", tables == 2, f"found {tables}/2")
        if tables != 2:
            print("\nSchema missing — apply the migration first:\n"
                  "  cd db && make local-upgrade\n")
            return 1

        indexes = (
            await session.execute(
                text("SELECT count(*) FROM pg_indexes WHERE indexname LIKE '%sra%'")
            )
        ).scalar()
        check("4 RBAC indexes present", indexes == 4, f"found {indexes}")

        await cleanup(session)

        # ── first login ──────────────────────────────────────────────────
        print("\nFirst login")
        uid, status, created = await provision_user(
            session, Identity(EMAIL, SUB, "Provisioning Check")
        )
        await session.commit()
        check("row created", created is True)
        check("user_id assigned", uid is not None)
        check("status defaults to active", status == "active", status)
        # Cache is keyed on user_sub (the id_token `sub`), not email — it survives a rename.
        check("cached", rbac.get_cached_user(SUB) == (uid, EMAIL, "active"))

        # ── repeat login ─────────────────────────────────────────────────
        print("\nRepeat login (token omits display_name)")
        uid2, _, created2 = await provision_user(session, Identity(EMAIL, SUB, None))
        await session.commit()
        row = (
            await session.execute(
                text("SELECT display_name, user_sub, last_login_at > first_login_at "
                     "FROM studio_user WHERE email = :e"),
                {"e": EMAIL},
            )
        ).one()
        check("not re-created", created2 is False)
        check("same user_id", uid2 == uid)
        check("display_name preserved, not nulled", row[0] == "Provisioning Check", str(row[0]))
        check("user_sub retained", row[1] == SUB)
        check("last_login_at advanced", row[2] is True)

        # ── email change ─────────────────────────────────────────────────
        # The design's §4.3 SQL raises here: ON CONFLICT (email) can't fire because the
        # email is new, so the insert collides on the UNIQUE user_sub instead.
        print("\nEmail change (same user_sub, new address)")
        uid3, _, _ = await provision_user(session, Identity(EMAIL_RENAMED, SUB, None))
        await session.commit()
        n_rows = (
            await session.execute(
                text("SELECT count(*) FROM studio_user WHERE user_sub = :s"), {"s": SUB}
            )
        ).scalar()
        old_gone = (
            await session.execute(
                text("SELECT count(*) FROM studio_user WHERE email = :e"), {"e": EMAIL}
            )
        ).scalar() == 0
        check("followed user_sub, same user_id", uid3 == uid)
        check("exactly one row for the sub (no duplicate identity)", n_rows == 1, f"{n_rows}")
        check("old address no longer resolves", old_gone)

        # ── deactivated ──────────────────────────────────────────────────
        print("\nDeactivated user")
        await session.execute(
            text("UPDATE studio_user SET status = 'deactivated' WHERE user_id = :u"),
            {"u": uid},
        )
        await session.commit()
        _, status4, _ = await provision_user(session, Identity(EMAIL_RENAMED, SUB, None))
        await session.commit()
        check("status survives re-sync (upsert must not reset it)", status4 == "deactivated", status4)

        # ── grant FK ─────────────────────────────────────────────────────
        # The reason provisioning exists at all: without a studio_user row, no grant can
        # be written, because user_id and granted_by are both NOT NULL FKs into it.
        print("\nRole grant against the provisioned row")
        await session.execute(
            text("INSERT INTO studio_role_assignment "
                 "(user_id, role, entity_type, entity_id, granted_by) "
                 "VALUES (:u, 'owner', 'skill', gen_random_uuid(), :u)"),
            {"u": uid},
        )
        await session.commit()
        grants = (
            await session.execute(
                text("SELECT count(*) FROM studio_role_assignment WHERE user_id = :u"),
                {"u": uid},
            )
        ).scalar()
        check("owner grant accepted", grants == 1)

        # ── super admin grant / revoke ───────────────────────────────────
        # Exercises the raw SQL the unit tests mock: the ON CONFLICT inference against
        # uq_sra_live_global, the FOR UPDATE lock in the last-admin guard, and ILIKE ESCAPE.
        print("\nSuper Admin management")
        await session.execute(
            text("UPDATE studio_user SET status = 'active' WHERE user_id = :u"), {"u": uid}
        )
        await session.commit()

        first = await rbac.grant_super_admin(session, uid, uid)
        await session.commit()
        check("granted", first is True)

        again = await rbac.grant_super_admin(session, uid, uid)
        await session.commit()
        check("re-grant is a no-op (uq_sra_live_global)", again is False)

        admins = await rbac.list_super_admins(session)
        check(
            "appears in the admin list",
            any(r.user_id == uid for r in admins),
            f"{len(admins)} live admin(s)",
        )

        # Self-revoke is refused before any DB work happens.
        try:
            await rbac.revoke_super_admin(session, uid, uid)
            check("self-revoke refused", False, "no exception raised")
        except rbac.CannotRevokeSelf:
            check("self-revoke refused", True)

        # A second admin, so the last-admin guard can be tested from both sides.
        other_id, _, _ = await rbac.provision_user_by_email(
            session, f"second.admin@{DOMAIN}"
        )
        await rbac.grant_super_admin(session, other_id, uid)
        await session.commit()
        check("provisioned a second admin by email alone", other_id is not None)

        # How many live admins are there in this database? The guard is global, so a real
        # pre-existing admin would change the arithmetic below.
        total = (
            await session.execute(
                text("SELECT count(*) FROM studio_role_assignment WHERE role = 'super_admin' "
                     "AND entity_type IS NULL AND revoked_at IS NULL")
            )
        ).scalar()

        await rbac.revoke_super_admin(session, other_id, uid)
        await session.commit()
        row = (
            await session.execute(
                text("SELECT revoked_at IS NOT NULL, revoked_by FROM studio_role_assignment "
                     "WHERE user_id = :u AND role = 'super_admin'"),
                {"u": other_id},
            )
        ).one()
        check("revoke is soft — row kept, revoked_at set", row[0] is True)
        check("revoked_by recorded", row[1] == uid)

        # Only meaningful when our two are the only admins; otherwise the guard correctly
        # allows the revoke and there is nothing to assert.
        if total == 2:
            try:
                await rbac.revoke_super_admin(session, uid, other_id)
                check("last admin protected", False, "revoke was allowed")
            except rbac.LastSuperAdmin:
                check("last admin protected", True)
        else:
            print(f"  SKIP  last-admin guard  [{total} live admins in this DB, not 2]")

        found = await rbac.search_users(session, "provisioning")
        check("search finds the provisioned user", any(r.user_id == uid for r in found))
        # A literal % must not turn into a match-everything wildcard.
        check("search escapes LIKE wildcards", await rbac.search_users(session, "%") == [])

        # ── ownership inventory (the GET /api/rbac/access payload) ────────
        # The unit tests fake the session, so this is the only place the casts get exercised:
        # `= ANY(uuid[])` in the liveness filter and jsonb_exists_any against a real JSONB
        # column. Runs here, after the super-admin section, so the caller holds a live GLOBAL
        # grant too — which the inventory must not report as an owned entity.
        print("\nOwnership inventory")
        # The skill is seeded through the ORM, the way create_skill does it. The eval job is NOT:
        # the EvalJob model carries columns that run_migration.py adds (eval_type, avg_*), and a
        # local DB that has not had it applied would fail the INSERT on a schema detail that has
        # nothing to do with what is being checked here. Raw SQL over the original NOT NULL set
        # works against both shapes.
        live_skill = Skill(
            skill_name=f"{ENTITY_MARKER}-{uuid.uuid4().hex[:8]}",
            skill_description="Ownership inventory fixture.",
            status="draft",
            # NOT NULL in the migrated table, whatever the model says — omitting them is a
            # NotNullViolation, not a default.
            created_by=EMAIL,
            last_updated_by=EMAIL,
            # For parity with create_skill. The migrated column is nullable with no default, so
            # the row lands live; the model's now() server_default only shapes create_all DDL.
            deleted_at=None,
        )
        session.add(live_skill)
        await session.flush()
        # Passes the enum member, not "skill", deliberately: this is the only place a
        # StudioEntityType reaches a real driver. Every unit test binds against a FakeSession, so
        # nothing else proves asyncpg accepts a str subclass for the CAST(:entity_type AS
        # studio_entity_type) parameter. The is_owner check further down does the same for a
        # SELECT. Reads of the returned inventory keep comparing plain strings — those assert
        # what Postgres sent back, which is a label, not a Python member.
        await rbac.grant_owner(
            session, uid, StudioEntityType.Skill, str(live_skill.skill_id)
        )

        eval_id = uuid.uuid4()
        await session.execute(
            text(
                "INSERT INTO eval_jobs "
                "  (eval_id, status, skill_ids, skill_names, dataset_id, total, completed, "
                "   correct, accuracy_pct, results) "
                "VALUES (CAST(:e AS uuid), 'completed', CAST(:sids AS jsonb), "
                "        CAST(:snames AS jsonb), :m, 1, 1, 1, 100.0, '[]')"
            ),
            {
                "e": str(eval_id),
                "sids": json.dumps([str(live_skill.skill_id)]),
                "snames": json.dumps([live_skill.skill_name]),
                "m": ENTITY_MARKER,
            },
        )
        await session.commit()

        inventory = await rbac.owned_entity_ids(session, uid)
        check(
            "inventory reports the live owned skill",
            str(live_skill.skill_id) in inventory.get("skill", []),
            f"{inventory}",
        )
        # The grant written earlier in this run points at a gen_random_uuid() skill that was
        # never inserted — the same shape as a grant whose skill was later soft-deleted.
        check(
            "grant on a nonexistent skill is filtered out",
            inventory.get("skill") == [str(live_skill.skill_id)],
            f"{len(inventory.get('skill', []))} skill id(s) reported",
        )
        # A dropped `entity_type IS NOT NULL` would surface the caller's global super_admin row
        # as an extra group keyed on None, so assert the exact key set, not just membership.
        check(
            "global super_admin grant is not reported as an owned entity",
            sorted(inventory) == ["skill"],
            f"groups={sorted(inventory)}",
        )

        # ── eval permission, the only way it is now decided ───────────────
        # Per-eval, at the point of action: read the parents off eval_jobs.skill_ids, then ask
        # owns_any about them. There is no inventory to check any more — GET /api/rbac/access
        # used to walk this backwards, from owned skills to the evals naming them, and that is
        # gone. This is the read require_eval_owner and eval_permissions both sit on, and it is
        # worth exercising live because `skill_ids` is JSONB with no CHECK constraint, so the
        # types it can return are a property of the data rather than of the schema.
        parents = await rbac.eval_job_skill_ids(session, str(eval_id))
        check(
            "eval names its parent skill",
            parents == [str(live_skill.skill_id)],
            f"{parents}",
        )
        check(
            "owner of the parent skill may act on the eval",
            await rbac.owns_any(session, uid, StudioEntityType.Skill, parents),
        )
        # None vs [] is load bearing: None is 404 ("no such eval"), [] is 403 ("exists, no
        # parent"). Collapsing them would confirm a fabricated eval_id is real.
        check(
            "unknown eval id is None, not []",
            await rbac.eval_job_skill_ids(session, str(uuid.uuid4())) is None,
        )
        check(
            "non-uuid eval id is None rather than a raised uuid cast",
            await rbac.eval_job_skill_ids(session, "not-a-uuid") is None,
        )

        # ── entity owner management (co-ownership) ────────────────────────
        # Three things the unit tests cannot reach, all of them raw SQL: the `FOR UPDATE OF ra`
        # join in the last-owner guard, the ON CONFLICT inference against uq_sra_live_scoped now
        # that grant_owner takes a separate granted_by, and — the one that is purely a property
        # of the index being PARTIAL — that re-granting a revoked owner inserts a second row
        # instead of colliding. Reuses `live_skill`, which uid already owns from the section
        # above.
        print("\nEntity owner management")
        skill_id = str(live_skill.skill_id)

        again_owner = await rbac.grant_owner(session, uid, "skill", skill_id)
        await session.commit()
        check("re-grant is a no-op (uq_sra_live_scoped)", again_owner is False)

        co_granted = await rbac.grant_entity_owner(
            session, other_id, "skill", skill_id, uid
        )
        await session.commit()
        check("co-owner granted", co_granted is True)
        attributed = (
            await session.execute(
                text("SELECT granted_by FROM studio_role_assignment "
                     "WHERE user_id = :u AND role = 'owner' AND entity_id = CAST(:e AS uuid) "
                     "  AND revoked_at IS NULL"),
                {"u": other_id, "e": skill_id},
            )
        ).scalar()
        check("granted_by is the granter, not the recipient", attributed == uid)

        owners = await rbac.list_entity_owners(session, "skill", skill_id)
        check(
            "both owners listed",
            {r.user_id for r in owners} == {uid, other_id},
            f"{len(owners)} owner(s)",
        )
        check(
            "grantor email resolved by the LEFT JOIN",
            any(r.user_id == other_id and r.granted_by_email for r in owners),
        )

        # The co-owner now sees the entity through the same inventory the UI boots from — which
        # is the whole point of the endpoint, and of never caching roles.
        co_inventory = await rbac.owned_entity_ids(session, other_id)
        check(
            "co-owner's /access inventory includes the skill",
            skill_id in co_inventory.get("skill", []),
            f"{co_inventory}",
        )
        # Enum member again — the SELECT half of the driver check above.
        check(
            "is_owner agrees",
            await rbac.is_owner(session, other_id, StudioEntityType.Skill, skill_id),
        )

        await rbac.revoke_entity_owner(session, other_id, "skill", skill_id, uid)
        await session.commit()
        revoked = (
            await session.execute(
                text("SELECT revoked_at IS NOT NULL, revoked_by FROM studio_role_assignment "
                     "WHERE user_id = :u AND role = 'owner' AND entity_id = CAST(:e AS uuid)"),
                {"u": other_id, "e": skill_id},
            )
        ).one()
        check("revoke is soft — row kept, revoked_at set", revoked[0] is True)
        check("revoked_by recorded", revoked[1] == uid)
        check(
            "revoked co-owner drops out of the inventory",
            skill_id not in (await rbac.owned_entity_ids(session, other_id)).get("skill", []),
        )

        # The partial index is what makes this work: it covers only `revoked_at IS NULL`, so the
        # revoked row is invisible to ON CONFLICT and the re-grant is an INSERT, not a no-op.
        # A non-partial unique index would silently return False here and leave the person out.
        regranted = await rbac.grant_entity_owner(
            session, other_id, "skill", skill_id, uid
        )
        await session.commit()
        check("re-granting a revoked owner works", regranted is True)
        rows = (
            await session.execute(
                text("SELECT count(*) FROM studio_role_assignment "
                     "WHERE user_id = :u AND role = 'owner' AND entity_id = CAST(:e AS uuid)"),
                {"u": other_id, "e": skill_id},
            )
        ).scalar()
        check("history preserved — two rows, one live", rows == 2, f"{rows} row(s)")

        # Refusals. NotAnOwner and NoSuchUser have to stay distinguishable, or a stale UI list
        # cannot tell "already removed" from "that account is gone".
        stranger_id, _, _ = await rbac.provision_user_by_email(
            session, f"not.an.owner@{DOMAIN}"
        )
        await session.commit()
        try:
            await rbac.revoke_entity_owner(session, stranger_id, "skill", skill_id, uid)
            check("non-owner revoke refused", False, "no exception raised")
        except rbac.NotAnOwner:
            check("non-owner revoke refused", True)
        try:
            await rbac.revoke_entity_owner(session, uuid.uuid4(), "skill", skill_id, uid)
            check("unknown user revoke refused distinctly", False, "no exception raised")
        except rbac.NoSuchUser:
            check("unknown user revoke refused distinctly", True)

        # The floor counts ACTIVE owners, so a deactivated co-owner must not satisfy it. Two live
        # grants on the entity at this point, one of them about to be unusable.
        await session.execute(
            text("UPDATE studio_user SET status = 'deactivated' WHERE user_id = :u"),
            {"u": other_id},
        )
        await session.commit()
        try:
            await rbac.revoke_entity_owner(session, uid, "skill", skill_id, uid)
            check("deactivated co-owner does not satisfy the floor", False, "revoke allowed")
        except rbac.LastOwner:
            check("deactivated co-owner does not satisfy the floor", True)
        # And the corollary — otherwise a sole active owner could never clean up a departed
        # colleague's grant.
        await rbac.revoke_entity_owner(session, other_id, "skill", skill_id, uid)
        await session.commit()
        check(
            "a deactivated owner can still be revoked",
            not await rbac.is_owner(session, other_id, "skill", skill_id),
        )

        try:
            await rbac.revoke_entity_owner(session, uid, "skill", skill_id, uid)
            check("last owner protected", False, "revoke was allowed")
        except rbac.LastOwner:
            check("last owner protected", True)

        # ── cleanup ──────────────────────────────────────────────────────
        await cleanup(session)
        left = (
            await session.execute(
                text("SELECT count(*) FROM studio_user WHERE email LIKE :d"),
                {"d": f"%@{DOMAIN}"},
            )
        ).scalar()
        seeded = (
            await session.execute(
                text("SELECT count(*) FROM skill WHERE skill_name LIKE :m"),
                {"m": f"{ENTITY_MARKER}-%"},
            )
        ).scalar()
        print("\nCleanup")
        check("test rows removed", left == 0, f"{left} left")
        check("seeded skill rows removed", seeded == 0, f"{seeded} left")

    print(
        f"\n{'FAILED: ' + ', '.join(failures) if failures else 'All checks passed.'}\n"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
