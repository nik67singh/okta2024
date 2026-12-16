"""Add the coworkers page-read policy to Studio RBAC (BTGAI-3773).

The /digital-coworkers page was gated on `skill:read`, so opening Coworker Skills to a tier
also opened Digital Coworkers, and the reverse. This gives the page its own `coworkers:read`
row, the same way 202610190000 did for Dashboard, Tools and Data, so an operator can open or
close it with PUT /api/rbac/policies/coworkers/read — no deploy. `read` already exists on
studio_rbac_action.

The row starts from the live `skill:read` floor rather than a fixed value, so the page stays
visible to exactly the callers who saw it before this revision, whatever an operator has since
set `skill:read` to. If there is no `skill:read` row nothing is inserted: the page was denying
everyone but Super Admins, and a missing `coworkers:read` row keeps doing that (require_policy()
fails closed on an unseeded pair). Like the other page-read rows it only decides what the Studio
UI renders; the digital-coworkers API routes keep their own guards and do not read it.

ADD VALUE runs in an autocommit block for the same reason as 202610190000: a label added by
ALTER TYPE cannot be used in the transaction that added it, and the seed INSERT below uses it.

Revision ID: 202610210002
Revises: 202610210001
Create Date: 2026-10-21
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "202610210002"
down_revision: Union[str, None] = "202610210001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_RESOURCES = ("coworkers",)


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

    # DO NOTHING so a row an operator already created by hand keeps its min_role. Page-read
    # rows are never owner-filtered, so filter_by_owner is not copied from skill:read.
    op.execute(
        """
        INSERT INTO studio_rbac_policy (resource, action, min_role, filter_by_owner)
        SELECT 'coworkers', 'read', min_role, false
        FROM studio_rbac_policy
        WHERE resource = 'skill' AND action = 'read'
        ON CONFLICT (resource, action) DO NOTHING
        """
    )


def downgrade() -> None:
    """Removes the coworkers:read row, whatever its min_role.

    The seed is derived from skill:read, so there is no fixed default to compare against, and
    nothing reads the row once this revision's code is gone. The enum label stays: Postgres
    has no ALTER TYPE ... DROP VALUE. That is harmless — an unused label grants nothing — but
    it means StudioRbacResource must keep this member for as long as the label exists, or
    verify_rbac_enums_match_db() fails startup.
    """
    op.execute(
        """
        DELETE FROM studio_rbac_policy
        WHERE resource = 'coworkers' AND action = 'read'
        """
    )
