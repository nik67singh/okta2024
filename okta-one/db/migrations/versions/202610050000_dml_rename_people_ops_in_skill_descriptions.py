"""dml_rename stale "People Ops" references in People Team skill descriptions

The People skills were renamed from "People Ops …" to "People Team …" in
``skill.skill_name``, but three descriptions still refer to the domain and to
their sibling skills by the old names (e.g. "Explains Okta HR/People Ops
POLICY", "use People Ops Knowledge"). Skill descriptions are bound as the
reasoner's tool descriptions, so the stale name leaks into user-facing replies
("I can open a People Ops case") — BTGAI-2743.

Rewrites only the stale substrings, in place, for three skills:

* ``8cbbb9f9-cabe-46b6-847f-f72e8be65cc3`` — People Team Knowledge.
* ``8cbbb9f9-cabe-46b6-847f-f72e8be65cc5`` — People Team ServiceNow.
* ``9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c`` — People Team Escalation.

Each UPDATE is gated on the skill_id and bumps ``updated_at``. Safe to re-run;
once the old names are gone the replaces are no-ops.

Revision ID: 202610050000
Revises: 202609280000
Create Date: 2026-10-05
"""
from alembic import op


revision = "202610050000"
down_revision = "202609280000"
branch_labels = None
depends_on = None


_SKILL_IDS = (
    "8cbbb9f9-cabe-46b6-847f-f72e8be65cc3",  # People Team Knowledge
    "8cbbb9f9-cabe-46b6-847f-f72e8be65cc5",  # People Team ServiceNow
    "9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c",  # People Team Escalation
)

# (old, new) pairs, applied in order. The skill-name and phrase forms go before
# the bare "HR/People Ops" so no partial overlap is rewritten twice.
_RENAMES = (
    ("that People Ops has designated", "that the People Team has designated"),
    ("People Ops ServiceNow", "People Team ServiceNow"),
    ("People Ops Knowledge", "People Team Knowledge"),
    ("People Ops Workday", "People Team Workday"),
    ("People Ops Escalation", "People Team Escalation"),
    ("HR/People Ops", "HR/People Team"),
)


def _apply(pairs) -> None:
    conn = op.get_bind()
    for skill_id in _SKILL_IDS:
        for old, new in pairs:
            conn.exec_driver_sql(
                "UPDATE public.skill "
                "SET skill_description = replace(skill_description, %s, %s), updated_at = NOW() "
                "WHERE skill_id = %s::uuid AND strpos(skill_description, %s) > 0",
                (old, new, skill_id, old),
            )


def upgrade() -> None:
    _apply(_RENAMES)


def downgrade() -> None:
    # Reverse each substitution, last-applied first.
    _apply(tuple((new, old) for old, new in reversed(_RENAMES)))
