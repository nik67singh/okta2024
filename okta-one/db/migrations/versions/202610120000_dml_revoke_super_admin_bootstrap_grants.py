"""dml_revoke the self-granted super_admin bootstrap grants (BTGAI-3830)

202609090000 (BTGAI-2808) and 202609230000 (BTGAI-3248) granted global `super_admin` to a
hardcoded list of emails by self-grant (`granted_by = user_id`). That skipped the audited
admin-appointment flow: the grants are keyed on email rather than an Okta identity and name
no approver. Those two migrations stay untouched so the history is exact; this one undoes
their effect.

Soft-revokes (revoked_at = now()) every live, global super_admin row for those emails that
is still SELF-granted, on every tier, including a database rebuilt from scratch (where the
two migrations above replay and this one then removes what they just created).

One bridge admin is deliberately KEPT: hrishikesh.kumar@okta.com. rbac.revoke_super_admin
refuses to remove the last admin but a migration bypasses that, and relying on someone to
re-grant an admin through the API before deploying is easy to miss. Keeping one self-granted
row means every tier, including a database rebuilt from scratch, always has a Super Admin who
can appoint the rest through POST /api/rbac/super-admins. The bridge admin's own row stays
self-granted; once another admin has granted them through the API, that row is the audited one.

Idempotent: a second run matches no rows. studio_user rows are left in place.

downgrade() is a no-op: re-granting would recreate the ungoverned grants this migration
exists to remove. Re-appoint through the API instead.

Revision ID: 202610120000
Revises: 202610090002
Create Date: 2026-10-12
"""
import logging
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "202610120000"
down_revision: Union[str, None] = "202610090002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.rbac_bootstrap")

# The one self-granted admin this migration leaves in place — see the module docstring.
_BRIDGE_ADMIN_EMAIL = "hrishikesh.kumar@okta.com"

# Union of the lists in 202609090000 and 202609230000.
_BOOTSTRAP_SUPER_ADMIN_EMAILS: tuple[str, ...] = (
    "aviral.shukla@okta.com",
    "rohith.sheri@okta.com",
    "madhu.nagle@okta.com",
    "rangoly.jain@okta.com",
    "nadhiya.balasubramanian@okta.com",
    "aneesh.dua@okta.com",
    "hrishikesh.kumar@okta.com",
    "uthaiah.bb@okta.com",
)


def upgrade() -> None:
    conn = op.get_bind()
    revoked = 0

    for email in _BOOTSTRAP_SUPER_ADMIN_EMAILS:
        if email == _BRIDGE_ADMIN_EMAIL:
            log.info("keeping bridge admin %s — not revoked.", email)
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
        "super_admin bootstrap revoke (BTGAI-3830) complete — revoked=%d self-granted row(s) "
        "of %d bootstrap email(s); bridge admin %s kept.",
        revoked,
        len(_BOOTSTRAP_SUPER_ADMIN_EMAILS),
        _BRIDGE_ADMIN_EMAIL,
    )


def downgrade() -> None:
    """No-op — see module docstring."""
