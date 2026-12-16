"""ddl_studio_role_add_any_user_and_skill_sme

Two new labels on the shared `studio_role` enum (`super_admin` | `owner` today):

`any_user` fixes a naming-confusion bug in `studio_rbac_policy.min_role`. That column
reuses `studio_role`, and for 5 of the 6 BTGAI-3248-gated (resource, action) pairs
`min_role='owner'` is accurate — those routes have a real ownership guard stacked next to
require_policy(). `(skill, create)` is the exception: POST /api/skills's only real guard
is require_authenticated(), with no ownership check at all ("Any active user may create" —
see skills/routes.py). So `min_role='owner'` there never meant "must own a skill" — it
meant "no floor beyond being signed in," a different concept wearing the `owner` label.
`any_user` names that concept explicitly. require_policy() needs no logic change: it
already treats anything other than 'super_admin' as a no-op pass-through, so `any_user`
behaves correctly the instant this label and a policy row using it exist.

`skill_sme` is a new, REAL per-skill grantable role — unlike `any_user`, this one also
becomes a valid `studio_role_assignment.role` value, not just a `studio_rbac_policy.min_role`
value. It exists to gate Feedback reads (POST /api/eval/feedback/parse) more tightly than
"any authenticated caller" without requiring full ownership: only a caller holding a live
`skill_sme` grant on at least one skill may read feedback when the (feedback, read) policy
row's min_role is 'skill_sme'. Granted/revoked/listed via the same generalized
grant_entity_owner/revoke_entity_owner/list_entity_owners functions `owner` uses
(middleware/rbac.py) — see that module for why _decide_ownership/require_owner/
require_entity_owner (the single-entity "must own THIS one" ladder) are deliberately left
untouched: `skill_sme` only ever needs an "SME of *any* skill" check (require_any_skill_sme,
mirroring require_any_skill_owner), never a single-entity check.

Adding the labels AND widening `studio_role_assignment`'s `scope_shape` CHECK constraint to
accept `skill_sme` (in the same scoped shape `owner` already uses — entity_type/entity_id
both NOT NULL) both happen in THIS migration, in that order — Postgres refuses to let a
value added by `ALTER TYPE ... ADD VALUE` be *compared* (e.g. in a CHECK constraint's
`role IN (...)`) within the same transaction that added it ("unsafe use of new value ...
New enum values must be committed before they can be used"). This is the two-step dance
`202607310003`'s docstring already flags as a future ADD VALUE would need. Rather than
split it across two migration files/deploys (db/migrations/env.py runs a whole `alembic
upgrade head` invocation as one transaction, so two files alone would not help — confirmed
by actually hitting the "unsafe use of new value" error while building this out), the
`ADD VALUE` statements below run inside `op.get_context().autocommit_block()`, which force-
commits ahead of the constraint statements that follow — same file, same `upgrade head`
invocation, no orchestration change needed.

Widening scope_shape is additive: every existing `owner`/`super_admin` row still satisfies
the exact same shape it always did — the `owner` half of the OR is spelled identically,
just also permitting `skill_sme` alongside it via `role IN ('owner', 'skill_sme')`.

`any_user` is deliberately never added to scope_shape's allowed roles — it is never valid in
studio_role_assignment.role, only in studio_rbac_policy.min_role (a different column, a
different table, no CHECK constraint of this shape). Omitting it here is what keeps that
true: an attempt to insert `role='any_user'` into studio_role_assignment still fails this
constraint exactly as before.

Postgres cannot drop an enum label, so there is no way to fully undo the ADD VALUE half of
this migration; see downgrade() for the CHECK-constraint half, which does revert cleanly.

Revision ID: 202609240002
Revises: 202609230000, 202609270000
Create Date: 2026-09-24

Note the revision ID and one leg of the merge no longer match what this was authored
against. It was authored as 202609240001 with down_revision=("202609230000",
"202609240000") — a merge of the RBAC-policy branch (202609210000 -> 202609230000) with
what was then the trunk tip, 202609240000. But 202609240001 was already claimed by
202609240001_ddl_agent_tools_protocol.py, which landed on main's trunk first (trunk moved
on to 202609240000 -> 202609240001[agent_tools_protocol] -> 202609260000 -> 202609270000)
while this migration was developed in parallel. Two files sharing one revision ID is what
alembic's "Revision ... is present more than once" warning flagged. Renamed to 202609240002
(free) and the trunk leg of the merge re-pointed from the stale 202609240000 to
202609270000, the trunk's real current tip, so the graph merges into a single line again
(matching the precedent in 202607310003's docstring for the same class of problem). The
202609230000 leg is unchanged — that branch still needs merging in, just against the
correct trunk tip.
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "202609240002"
down_revision: Union[str, Sequence[str], None] = ("202609230000", "202609270000")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            """
            DO $$ BEGIN
                ALTER TYPE studio_role ADD VALUE 'any_user';
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$
            """
        )
        op.execute(
            """
            DO $$ BEGIN
                ALTER TYPE studio_role ADD VALUE 'skill_sme';
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$
            """
        )

    op.execute("ALTER TABLE studio_role_assignment DROP CONSTRAINT IF EXISTS scope_shape")
    op.execute(
        """
        ALTER TABLE studio_role_assignment ADD CONSTRAINT scope_shape CHECK (
            (role = 'super_admin' AND entity_type IS     NULL AND entity_id IS     NULL) OR
            (role IN ('owner', 'skill_sme') AND entity_type IS NOT NULL AND entity_id IS NOT NULL)
        )
        """
    )


def downgrade() -> None:
    """Reverts scope_shape to its original owner/super_admin-only two-shape form.

    Do not run this while any live `skill_sme` grant exists: ALTER TABLE ... ADD CONSTRAINT
    validates every existing row against the new (narrower) constraint by default, so a live
    skill_sme row would make this downgrade fail outright — which is the safe outcome, not a
    bug to work around. Revoke every skill_sme grant first if a genuine rollback is needed.

    The enum labels themselves stay forever once committed — Postgres has no
    ALTER TYPE ... DROP VALUE.
    """
    op.execute("ALTER TABLE studio_role_assignment DROP CONSTRAINT IF EXISTS scope_shape")
    op.execute(
        """
        ALTER TABLE studio_role_assignment ADD CONSTRAINT scope_shape CHECK (
            (role = 'super_admin' AND entity_type IS     NULL AND entity_id IS     NULL) OR
            (role = 'owner'       AND entity_type IS NOT NULL AND entity_id IS NOT NULL)
        )
        """
    )
