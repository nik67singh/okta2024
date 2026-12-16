"""Add the global Studio reviewer role.

Reviewers can test agents and submit feedback, but the role is not scoped to a
particular skill. It therefore uses the same NULL entity shape as super_admin
while retaining its own authorization behavior in the application.

Revision ID: 202610130000
Revises: 202610210002
Create Date: 2026-10-13
"""

from typing import Union

from alembic import op

revision: str = "202610130000"
down_revision: Union[str, None] = "202610210002"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # PostgreSQL requires a newly added enum value to be committed before a
    # CHECK constraint can compare against it.
    with op.get_context().autocommit_block():
        op.execute(
            """
            DO $$ BEGIN
                ALTER TYPE studio_role ADD VALUE 'reviewer';
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$
            """
        )

    op.execute("ALTER TABLE studio_role_assignment DROP CONSTRAINT IF EXISTS scope_shape")
    op.execute(
        """
        ALTER TABLE studio_role_assignment ADD CONSTRAINT scope_shape CHECK (
            (role IN ('super_admin', 'reviewer') AND entity_type IS NULL AND entity_id IS NULL) OR
            (role IN ('owner', 'skill_sme') AND entity_type IS NOT NULL AND entity_id IS NOT NULL)
        )
        """
    )


def downgrade() -> None:
    # Enum labels cannot be removed safely in PostgreSQL. Reviewer assignments
    # must be removed before restoring the previous shape because scope_shape
    # applies to revoked rows too.
    op.execute(
        """
        DELETE FROM studio_role_assignment
        WHERE role = 'reviewer'
        """
    )
    op.execute("ALTER TABLE studio_role_assignment DROP CONSTRAINT IF EXISTS scope_shape")
    op.execute(
        """
        ALTER TABLE studio_role_assignment ADD CONSTRAINT scope_shape CHECK (
            (role = 'super_admin' AND entity_type IS NULL AND entity_id IS NULL) OR
            (role IN ('owner', 'skill_sme') AND entity_type IS NOT NULL AND entity_id IS NOT NULL)
        )
        """
    )
