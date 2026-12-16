"""Make 'owner' assumable and 'super_admin' no longer assumable.

The assumable `studio_role` labels change from ('super_admin', 'skill_sme', 'any_user')
to ('owner', 'skill_sme', 'any_user'). Assuming super_admin made the actor an effective
super admin, which bypasses per-entity ownership checks, so a Super Admin "viewing as
Admin" could edit skills they do not own. An assumed owner is instead limited to the
entities the real user owns (see middleware/rbac.py).

Live 'super_admin' assumptions are deleted first: they last at most an hour, and the
tightened CHECK could not otherwise be added. Downgrade restores the old CHECK; rows
assuming 'owner' are deleted for the same reason.

Revision ID: 202610210001
Revises: 202610210000
Create Date: 2026-10-21
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610210001"
down_revision: Union[str, None] = "202610210000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM studio_role_assumption WHERE assumed_role = 'super_admin'")
    op.execute(
        "ALTER TABLE studio_role_assumption "
        "DROP CONSTRAINT studio_role_assumption_valid_role"
    )
    op.execute(
        """
        ALTER TABLE studio_role_assumption
        ADD CONSTRAINT studio_role_assumption_valid_role
            CHECK (assumed_role IN ('owner', 'skill_sme', 'any_user'))
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM studio_role_assumption WHERE assumed_role = 'owner'")
    op.execute(
        "ALTER TABLE studio_role_assumption "
        "DROP CONSTRAINT studio_role_assumption_valid_role"
    )
    op.execute(
        """
        ALTER TABLE studio_role_assumption
        ADD CONSTRAINT studio_role_assumption_valid_role
            CHECK (assumed_role IN ('super_admin', 'skill_sme', 'any_user'))
        """
    )
