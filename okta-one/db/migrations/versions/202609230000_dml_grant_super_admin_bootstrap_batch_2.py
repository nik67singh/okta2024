"""dml_grant super_admin role to a second bootstrap admin batch (BTGAI-3248)

Same mechanism as 202609090000 (BTGAI-2808's original bootstrap list), applied to a second
batch of emails. rbac_routes.py's "Appointing the FIRST Super Admin" section documents why a
migration — not a hand-written INSERT run manually against each environment — is the graceful
way to bootstrap: it runs automatically as part of the normal migration chain on every tier,
so nobody ever hand-writes SQL against prod to grant the next admin.

Identical two-problem shape as 202609090000, solved the same way:

1. **No pre-existing granter.** Self-grant: each target's `granted_by` is their own `user_id`,
   mirroring rbac.py's grant_owner()/grant_owners() precedent for "no principal exists yet".

2. **No pre-existing studio_user row.** Provisioned first (INSERT ... ON CONFLICT (email) DO
   NOTHING), mirroring rbac.provision_user_by_email's get-or-create semantics.

Idempotent end to end, same as 202609090000:
  * the studio_user provision is ON CONFLICT (email) DO NOTHING
  * the role grant is ON CONFLICT (user_id, role) WHERE revoked_at IS NULL AND
    entity_type IS NULL DO NOTHING — restating uq_sra_live_global's partial predicate
  * a target whose studio_user.status is not 'active' is SKIPPED with a logged warning,
    never hard-failed

downgrade() soft-revokes (revoked_at = now()) rather than deleting, scoped to
`granted_by = user_id` so it never touches a grant a real admin issued afterward.

Revision ID: 202609230000
Revises: 202609210000
Create Date: 2026-09-23
"""
import logging
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "202609230000"
down_revision: Union[str, None] = "202609210000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.rbac_bootstrap")

# BTGAI-3248 second bootstrap batch — see 202609090000 (BTGAI-2808) for the first.
_SUPER_ADMIN_EMAILS: tuple[str, ...] = (
    "aneesh.dua@okta.com",
    "hrishikesh.kumar@okta.com",
    "uthaiah.bb@okta.com",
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
        #    to call the API and be the granter — see module docstring.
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
        "super_admin bootstrap batch 2 (BTGAI-3248) complete — provisioned=%d granted=%d "
        "already_granted=%d skipped_inactive=%d total_targets=%d",
        provisioned, granted, already_granted, skipped_inactive,
        len(_SUPER_ADMIN_EMAILS),
    )


def downgrade() -> None:
    """Soft-revoke exactly the self-granted rows this migration created.

    Scoped to granted_by = user_id (true only for a self-grant) so a legitimate admin's
    later re-grant of the same person — which would carry a DIFFERENT granted_by — is never
    touched. studio_user rows provisioned by upgrade() are intentionally left in place — see
    202609090000's downgrade() docstring for the same reasoning.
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
        "super_admin bootstrap batch 2 (BTGAI-3248) downgrade complete — revoked=%d "
        "self-granted row(s). studio_user rows intentionally left in place (see docstring).",
        revoked,
    )
