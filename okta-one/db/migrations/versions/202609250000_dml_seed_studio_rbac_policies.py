"""Seed default Studio RBAC policies.

Establishes the initial policy matrix for every environment. Deployments may override any
row afterward through the RBAC policy API; runtime authorization reads the current database
values on every request.

The upgrade is idempotent and deliberately uses ON CONFLICT so an environment applying this
revision receives the declared defaults even if rows were provisioned manually beforehand.
The downgrade removes only rows that still match these defaults, preserving any policy an
operator changed through the API after this migration ran.

Revision ID: 202609250000
Revises: 202609240002
Create Date: 2026-09-25

Re-parented from 202609240001 to 202609240002: this revision's `any_user`/`skill_sme`
min_role values require the enum labels added by ddl_studio_role_add_any_user_and_skill_,
which was renamed 202609240001 -> 202609240002 to resolve a revision ID collision with an
unrelated migration (see that file's docstring).
"""
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "202609250000"
down_revision: str = "202609240002"
branch_labels = None
depends_on = None


_POLICIES = """
    VALUES
        ('skill',   'create', 'any_user',  false),
        ('skill',   'edit',   'owner',     true),
        ('skill',   'read',   'any_user',  false),
        ('chat',    'use',    'skill_sme', false),
        ('eval_run','run',    'owner',     false),
        ('eval_run','read',   'any_user',  false),
        ('dataset', 'upload', 'any_user',  false),
        ('feedback','read',   'owner',     true)
"""


def upgrade() -> None:
    op.execute(
        f"""
        INSERT INTO studio_rbac_policy (resource, action, min_role, filter_by_owner)
        {_POLICIES}
        ON CONFLICT (resource, action) DO UPDATE
        SET min_role = EXCLUDED.min_role,
            filter_by_owner = EXCLUDED.filter_by_owner,
            updated_at = now()
        """
    )


def downgrade() -> None:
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
