"""dml_update skill descriptions for T&E and Dex meta skills

Refreshes ``skill.skill_description`` for two skills:

* ``edafeffa-d4b1-4ba9-a0ef-490011b05688`` — Travel & Expense policy skill.
* ``bcc2420f-f8e2-449a-8a56-df097094d5a8`` — the Dex meta/about skill.

Each UPDATE is gated on the skill_id and also bumps ``updated_at``. Safe to
re-run; a second run simply rewrites the same text.

Parented onto 202607310003 (the studio RBAC schema), which is the current head
— not 202608010002, the reseed backfill it was authored against. Chaining after
the tip keeps the revision graph on a single line; branching off 202608010002
would create two heads and make ``alembic upgrade head`` abort. Ordering is
safe: this revision only rewrites two skill_description values and touches no
table the RBAC migration created.

Revision ID: 202608030000
Revises: 202607310003
Create Date: 2026-08-03
"""
from alembic import op


revision = "202608030000"
down_revision = "202607310003"
branch_labels = None
depends_on = None


_TE_SKILL_ID = "edafeffa-d4b1-4ba9-a0ef-490011b05688"
_TE_DESCRIPTION = (
    "Assists employees with travel and expense related policy queries including "
    "reimbursement limits, travel policies, per diem rates, and expense report "
    "submission guidelines. Covers employee, vendor, and contractor expense "
    "policies. Use to: check the status of the caller's existing tavel and "
    "expenses cases, draft/submit a new expense case, or follow up on one; or "
    "when the user explicitly asks to \"raise an expenses ticket\", \"open an "
    "expenses case\", or \"talk to T&E\""
)

_DEX_SKILL_ID = "bcc2420f-f8e2-449a-8a56-df097094d5a8"
_DEX_DESCRIPTION = (
    "Handles questions about the assistant (Dex) itself — its identity, "
    "supported topics, current capabilities, and upcoming features on the "
    "roadmap."
)


def upgrade() -> None:
    conn = op.get_bind()
    for skill_id, description in (
        (_TE_SKILL_ID, _TE_DESCRIPTION),
        (_DEX_SKILL_ID, _DEX_DESCRIPTION),
    ):
        conn.exec_driver_sql(
            "UPDATE public.skill "
            "SET skill_description = %s, updated_at = NOW() "
            "WHERE skill_id = %s::uuid",
            (description, skill_id),
        )


def downgrade() -> None:
    # Prior descriptions were not captured; restoring them is not possible.
    # Intentional no-op.
    pass
