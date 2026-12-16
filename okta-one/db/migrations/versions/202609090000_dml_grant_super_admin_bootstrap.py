"""dml_grant super_admin role to the PROD-readiness bootstrap admin list (BTGAI-2808)

Grants the global `super_admin` role to a short, explicit list of user emails. This is the
out-of-band bootstrap path the ticket calls for: today there is no code-level admin list and
no role-management API bootstrap, so — per 202607310003's own docstring — "until a global
super_admin row is inserted directly into studio_role_assignment nobody holds Super Admin."
This migration is that insertion.

Two problems a fresh/UAT/prod environment can have simultaneously, both handled here:

1. **No pre-existing granter.** `studio_role_assignment.granted_by` is NOT NULL and FKs into
   studio_user, but there may be zero live super_admin rows to attribute the grant to.
   Resolved by SELF-GRANT: each target's `granted_by` is their own `user_id`. This mirrors
   rbac.py's own precedent for the same "no principal exists yet" shape — grant_owner() and
   grant_owners() both default granted_by to the target themselves, "there is no system
   principal to attribute it to" — and list_super_admins()/list_entity_owners() already
   defensively outer-join on granted_by specifically to tolerate runbook-seeded rows like
   this one. No designated "first" email, no sentinel row: every target is symmetric.

2. **No pre-existing studio_user row.** A target may never have opened Studio. Resolved by
   provisioning studio_user by email first (INSERT ... ON CONFLICT (email) DO NOTHING),
   mirroring rbac.provision_user_by_email's get-or-create semantics, so the FK the grant
   needs is always satisfiable before the grant statement runs.

Idempotent end to end:
  * the studio_user provision is ON CONFLICT (email) DO NOTHING
  * the role grant is ON CONFLICT (user_id, role) WHERE revoked_at IS NULL AND
    entity_type IS NULL DO NOTHING — restating uq_sra_live_global's partial predicate so
    Postgres infers that index, exactly as rbac.grant_super_admin() does
  * a target whose studio_user.status is not 'active' is SKIPPED with a logged warning,
    never hard-failed — mirrors rbac.grant_super_admin's TargetDeactivated guard, which
    exists because resolve_principal() refuses a deactivated user regardless, so granting
    to one would silently do nothing anyway.

Email list is hardcoded inline rather than read from a versions/data/*.sql dump. The dump
convention (see 202608070001) exists for bulk utterance/topic seed content (hundreds of
rows, up to ~1MB) that is unreadable as literal Python; a short admin email list is the
opposite case and belongs directly in the diff a reviewer is looking at, same as the
hardcoded literals in 202607310001 and 202608030000.

downgrade() soft-revokes (revoked_at = now()) rather than deleting, consistent with this
table's own design ("Revoke is soft ... Rows are never deleted, so the grant/revoke history
stays auditable" — 202607310003) and with every other revoke path in rbac.py. It is scoped
to `granted_by = user_id` (i.e., rows this self-grant created) so it never touches a grant a
real admin issued through the app afterward. The provisioned studio_user rows are
deliberately left in place — see the module-level note above downgrade().

Revision ID: 202609090000
Revises: 202608280000
Create Date: 2026-09-09
"""
import logging
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "202609090000"
down_revision: Union[str, None] = "202608280000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.rbac_bootstrap")

# BTGAI-2808 PROD-readiness super_admin bootstrap list.
_SUPER_ADMIN_EMAILS: tuple[str, ...] = (
    "aviral.shukla@okta.com",
    "rohith.sheri@okta.com",
    "madhu.nagle@okta.com",
    "rangoly.jain@okta.com",
    "nadhiya.balasubramanian@okta.com",
)


def upgrade() -> None:
    conn = op.get_bind()
    provisioned = granted = already_granted = skipped_inactive = 0

    for raw_email in _SUPER_ADMIN_EMAILS:
        email = raw_email.strip().lower()

        # Guard: skip empty/whitespace-only entries
        if not email:
            log.warning("skipping empty email entry in _SUPER_ADMIN_EMAILS")
            continue

        # 1. Provision the identity row if this target has never signed in.
        #    Mirrors rbac.provision_user_by_email's get-or-create-by-email shape.
        provision_result = conn.exec_driver_sql(
            "INSERT INTO studio_user (email, status) VALUES (%s, 'active') "
            "ON CONFLICT (email) DO NOTHING",
            (email,),
        )
        if provision_result.rowcount:
            provisioned += 1

        # 2. Read back status — needed both to log a skip and to gate the grant below.
        row = conn.exec_driver_sql(
            "SELECT user_id, status FROM studio_user WHERE email = %s", (email,)
        ).fetchone()
        if row is None:
            # Cannot happen: step 1 guarantees a row exists (inserted or pre-existing).
            # Guarded anyway rather than trusting that invariant against a raw SQL path.
            log.warning("studio_user row for %s missing immediately after provisioning "
                        "— skipping grant.", email)
            continue
        user_id, status = row

        if status != "active":
            skipped_inactive += 1
            log.warning(
                "skipping super_admin grant for %s — studio_user.status=%r "
                "(mirrors rbac.grant_super_admin's TargetDeactivated guard: a deactivated "
                "user is refused at resolve_principal regardless, so the grant would never "
                "take effect).",
                email, status,
            )
            continue

        # 3. Idempotent, SELF-granted global super_admin row. granted_by = user_id because
        #    this migration IS the out-of-band bootstrap path for when no admin exists yet
        #    to call the API and be the granter — see module docstring §1.
        #    Use VALUES (not SELECT) to avoid a race where the row is deleted between
        #    validation above and this insert, which would incorrectly log as "already_granted".
        grant_result = conn.exec_driver_sql(
            "INSERT INTO studio_role_assignment "
            "(user_id, role, entity_type, entity_id, granted_by) "
            "VALUES (%s, 'super_admin'::studio_role, NULL, NULL, %s) "
            "ON CONFLICT (user_id, role) WHERE revoked_at IS NULL AND entity_type IS NULL "
            "DO NOTHING",
            (user_id, user_id),
        )
        if grant_result.rowcount:
            granted += 1
        else:
            already_granted += 1
            log.info("super_admin grant for %s already live — no-op.", email)

    log.info(
        "super_admin bootstrap (BTGAI-2808) complete — provisioned=%d granted=%d "
        "already_granted=%d skipped_inactive=%d total_targets=%d",
        provisioned, granted, already_granted, skipped_inactive,
        len(_SUPER_ADMIN_EMAILS),
    )


def downgrade() -> None:
    """Soft-revoke exactly the self-granted rows this migration created.

    Scoped to granted_by = user_id (true only for a self-grant) so a legitimate admin's
    later re-grant of the same person — which would carry a DIFFERENT granted_by — is never
    touched. studio_user rows provisioned by upgrade() are intentionally left in place: by
    the time anyone runs a downgrade, the person may have logged in for real and accumulated
    genuine studio_user state (user_sub, first_login_at, other role grants), and an inert
    identity row with no live role is harmless — consistent with this schema's own
    "absence of a grant is the read-only default" design.
    """
    conn = op.get_bind()
    revoked = 0

    for raw_email in _SUPER_ADMIN_EMAILS:
        email = raw_email.strip().lower()

        # Guard: skip empty/whitespace-only entries
        if not email:
            log.warning("skipping empty email entry in _SUPER_ADMIN_EMAILS during downgrade")
            continue

        result = conn.exec_driver_sql(
            "UPDATE studio_role_assignment SET revoked_at = now(), revoked_by = user_id "
            "WHERE role = 'super_admin' AND entity_type IS NULL AND revoked_at IS NULL "
            "AND granted_by = user_id "
            "AND user_id = (SELECT user_id FROM studio_user WHERE email = %s)",
            (email,),
        )
        revoked += result.rowcount or 0

    log.info(
        "super_admin bootstrap (BTGAI-2808) downgrade complete — revoked=%d self-granted "
        "row(s). studio_user rows intentionally left in place (see docstring).",
        revoked,
    )
