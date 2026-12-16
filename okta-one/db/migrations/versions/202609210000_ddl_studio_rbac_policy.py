"""ddl_studio_rbac_policy — RBAC policy table (BTGAI-3248)

Studio is doing a temporary, limited-capability production release. For its duration,
prod RBAC on a handful of routes (Expert Agent create/edit, Chat, Eval run, Dataset
upload, Feedback read) must be stricter than UAT — Super Admin only, rather than the
existing owner-or-admin rule — without forking any code path. The RFD's answer is to
make the rule itself a data row instead of an `if` branch: one row per (resource, action)
naming the minimum role the route requires.

No `environment` column. Each deploy tier (dev/uat/prod) runs its own separate Aurora
cluster (see cicd/ci.yaml), so a row in one cluster's studio_rbac_policy table is never
visible to another tier's app instance — there is nothing for a column to disambiguate
within a single table. It was tried and removed: this migration chain runs unconditionally
against every tier's cluster (no per-environment signal at migration time), so an
`environment`-keyed seed migration would insert every tier's rows into every cluster,
and two migrations touching the same (resource, action) key with different environment
values would silently clobber each other via ON CONFLICT. Rows are written per-cluster
through the RBAC admin API instead (a POST/PUT route backed by this table — see
rbac_routes.py), never through Alembic DML, so each tier only ever holds its own rows.

Every column that names a closed set is a real Postgres ENUM, not TEXT+CHECK, matching
202607310003's studio_role / studio_entity_type precedent — a typo string is rejected at
the database boundary, not merely undetected until a lookup silently misses. Two new
types, one reused:

  studio_rbac_resource     'skill' | 'chat' | 'eval_run' | 'dataset' | 'feedback' — exactly
                           the resources BTGAI-3248 names. Tools and UDP Data are explicitly
                           unchanged between UAT and prod, so they have no member.
  studio_rbac_action       'create' | 'edit' | 'use' | 'run' | 'upload' | 'read'.
  min_role                 REUSES the existing `studio_role` enum ('owner' | 'super_admin')
                           from 202607310003 rather than a duplicate type with identical
                           labels — this table's min_role means exactly the same thing
                           studio_role_assignment.role does, just read as a floor rather
                           than a grant.

`filter_by_owner` is the scoped-policy switch. For a target route such as Skill edit,
require_policy uses the target id when this is true, so the qualifying role must apply to
that entity rather than any entity. For a collection route such as Feedback read, the
handler uses the same flag to restrict returned rows to qualifying skill assignments.

Adding a label to the two enums above later costs the same two-step ALTER TYPE ...
ADD VALUE dance studio_entity_type's docstring describes (a new label cannot be used in
the same transaction that adds it) — accepted deliberately in exchange for the DB
rejecting a typo outright, per BTGAI-3248 follow-up review.

The unique index is the only structure the lookup needs — one indexed read per gated
request, no caching (policy rows are ops-driven and change rarely, and the codebase's
own precedent in rbac.py's _user_cache doc is that role/ownership decisions should NOT
be cached, only identity).

Purely additive and replay-safe: CREATE ... IF NOT EXISTS throughout, and every enum
creation is wrapped in a duplicate_object-tolerant DO block (Postgres has no
CREATE TYPE IF NOT EXISTS). Ships with zero rows — see the module note above on why
rows come from the admin API, not a seed migration.

Revision ID: 202609210000
Revises: 202609110002
Create Date: 2026-09-21
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "202609210000"
down_revision: Union[str, None] = "202609110002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE studio_rbac_resource AS ENUM (
                'skill', 'chat', 'eval_run', 'dataset', 'feedback'
            );
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$
        """
    )
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE studio_rbac_action AS ENUM (
                'create', 'edit', 'use', 'run', 'upload', 'read'
            );
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS studio_rbac_policy (
            id               UUID                     PRIMARY KEY DEFAULT gen_random_uuid(),
            resource         studio_rbac_resource     NOT NULL,
            action           studio_rbac_action       NOT NULL,
            min_role         studio_role              NOT NULL,
            filter_by_owner  BOOLEAN                  NOT NULL DEFAULT false,
            created_at       TIMESTAMPTZ              NOT NULL DEFAULT now(),
            updated_at       TIMESTAMPTZ              NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        COMMENT ON TABLE studio_rbac_policy IS
        'RBAC rules for BTGAI-3248''s temporary limited-capability prod release. One row
per (resource, action) naming the minimum role the route requires. Not environment-keyed:
each deploy tier runs its own Aurora cluster, so a row here is already scoped to whichever
tier''s database it lives in. require_policy() (middleware/rbac.py) reads the row as the
complete role requirement and evaluates it against the static application role hierarchy.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN studio_rbac_policy.min_role IS
        'Reuses studio_role (owner | super_admin) from 202607310003 — this column means
exactly what studio_role_assignment.role means, read as a minimum floor rather than a
grant.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN studio_rbac_policy.filter_by_owner IS
        'When true, target routes require min_role on the target entity and collection
    routes restrict rows to entities where the caller meets min_role. Default false allows
    a qualifying scoped role on any entity and applies no collection filtering.'
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_studio_rbac_policy_lookup
            ON studio_rbac_policy (resource, action)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS studio_rbac_policy")
    op.execute("DROP TYPE IF EXISTS studio_rbac_action")
    op.execute("DROP TYPE IF EXISTS studio_rbac_resource")
