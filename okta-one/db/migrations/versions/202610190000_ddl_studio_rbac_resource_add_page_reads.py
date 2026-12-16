"""Add dashboard/tools/data page-read policies to Studio RBAC (BTGAI-3773).

Studio's no-role experience gates each page on a studio_rbac_policy row, so an operator
can open a page to users without a Studio role by changing that row's min_role through
PUT /api/rbac/policies/{resource}/{action} — no deploy. Coworker Skills, Play, Datasets
and Observability already had a read-level row (skill:read, chat:use, eval_run:read,
feedback:read). Dashboard, Tools and Data had none, so this adds the three resource labels
and seeds one `read` row for each. `read` already exists on studio_rbac_action.

Seeded at min_role 'skill_sme' so the pages behave exactly as before this revision: shown
to anyone holding a live owner or SME grant (or a Super Admin), and the access-required
state for a signed-in user with no Studio role. These rows only decide what the Studio UI
renders; the Tools and Data API routes keep their own guards and do not read them.

ADD VALUE runs in an autocommit block for the same reason as 202609240002: a label added
by ALTER TYPE cannot be used in the transaction that added it, and the seed INSERT below
uses all three.

Revision ID: 202610190000
Revises: 202610160000
Create Date: 2026-10-19
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "202610190000"
down_revision: Union[str, None] = "202610160000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_RESOURCES = ("dashboard", "tools", "data")

_POLICIES = """
    VALUES
        ('dashboard', 'read', 'skill_sme', false),
        ('tools',     'read', 'skill_sme', false),
        ('data',      'read', 'skill_sme', false)
"""


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for resource in _RESOURCES:
            op.execute(
                f"""
                DO $$ BEGIN
                    ALTER TYPE studio_rbac_resource ADD VALUE '{resource}';
                EXCEPTION WHEN duplicate_object THEN NULL;
                END $$
                """
            )

    # DO NOTHING rather than 202609250000's DO UPDATE: if an operator already created one
    # of these rows by hand, their min_role is the one to keep.
    op.execute(
        f"""
        INSERT INTO studio_rbac_policy (resource, action, min_role, filter_by_owner)
        {_POLICIES}
        ON CONFLICT (resource, action) DO NOTHING
        """
    )


def downgrade() -> None:
    """Removes the seeded rows that still match their defaults.

    The enum labels stay: Postgres has no ALTER TYPE ... DROP VALUE. That is harmless —
    an unused label grants nothing — but it means StudioRbacResource must keep these
    members for as long as the labels exist, or verify_rbac_enums_match_db() fails startup.
    """
    op.execute(
        f"""
        DELETE FROM studio_rbac_policy AS policy
        USING ({_POLICIES}) AS seeded(resource, action, min_role, filter_by_owner)
        WHERE policy.resource = seeded.resource::studio_rbac_resource
          AND policy.action = seeded.action::studio_rbac_action
          AND policy.min_role = seeded.min_role::studio_role
          AND policy.filter_by_owner = seeded.filter_by_owner
        """
    )
