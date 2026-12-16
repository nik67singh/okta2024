"""Add short-lived Studio role assumptions.

A Super Admin picks one of the three fixed `studio_role` labels — 'super_admin',
'skill_sme', or 'any_user' — to simulate; there is no target user anymore. The real
actor's identity never changes, only their effective permission rank is overridden
for the duration (strict simulation — real grants are ignored while a role is
assumed; see middleware/rbac.py).

Revision ID: 202609280000
Revises: 202609250000
Create Date: 2026-09-26

Renamed from 202609260000: that ID was already claimed by
202609260000_ddl_studio_feedback.py, which landed on main's trunk first while this
migration was developed in parallel. Renamed to 202609280000 (free); down_revision is
unchanged at 202609250000, the trunk tip this was authored against.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202609280000"
down_revision: Union[str, None] = "202609250000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE studio_role_assumption (
            assumption_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            actor_user_id UUID NOT NULL REFERENCES studio_user(user_id),
            assumed_role studio_role NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            CONSTRAINT studio_role_assumption_valid_role
                CHECK (assumed_role IN ('super_admin', 'skill_sme', 'any_user')),
            CONSTRAINT studio_role_assumption_positive_duration
                CHECK (expires_at > created_at)
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_studio_role_assumption_live_actor
        ON studio_role_assumption (actor_user_id)
        WHERE revoked_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS studio_role_assumption")
