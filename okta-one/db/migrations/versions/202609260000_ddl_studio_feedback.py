"""add studio_feedback table (BTGAI-3415)

Adds a first-party ``studio_feedback`` table for the Test-tab chat surface's
thumbs-up/down + "Report a problem?" feedback (BTGAI-3288). Until now there
has been no submission path for this feedback at all — the only existing
feedback machinery is a different, older chat UI whose store is okta-one's
own ``feedback`` table, which lives in the *middleware* Postgres database.
Studio does not hold a write connection to that database by design (see
``Studio/apps/api/config.py``'s own comment on the boundary), so this table
is a new, Studio-owned store rather than an extension of that one — resolved
explicitly in a Slack thread with Deepankar Chanda and Aneesh Dua rather than
assumed.

Named ``studio_feedback`` rather than the plainer ``feedback`` deliberately,
matching the ``studio_datasets``/``studio_user`` naming precedent established
in 202609240000 and 202606190000: a same-named ``feedback`` table already
exists elsewhere (the middleware chain) and a distinct, Studio-prefixed name
avoids any confusion between the two stores.

``category`` is a real Postgres ENUM (not TEXT), matching
``skill_utterance.utterance_type``'s existing enum convention
(``create_type=False`` on the ORM side — the type is owned by this
migration, not by SQLAlchemy). Only four literal values exist per the
ticket's fixed UI taxonomy, so there is no open-ended set to accommodate.

``routed_skill_id``/``correct_skill_id`` are FKs into ``skill(skill_id)``
rather than plain text, so an app-level bug (submitting a made-up skill id)
is caught by Postgres — the same reasoning ``eval_jobs.rerun_of`` used in
202609240000. Both are nullable: ``routed_skill_id`` is only known when the
chat response actually resolved to a skill (guardrail-blocked responses have
none), and ``correct_skill_id`` is only populated when ``category =
'misrouted'``. The matching ``*_name`` columns are denormalized copies of the
resolved skill name at submission time, so a later reviewer (or the
Test-tab UI re-rendering a stored submission) never needs a join just to
display what was already resolved once, and the display value survives even
if the skill referenced is later renamed or soft-deleted.

Append-only, matching the middleware ``feedback`` table's own resolved
convention: a resubmission on the same message inserts a new row rather than
overwriting the previous one, so there is no ``updated_at`` and no unique
constraint on ``(thread_id, message_id)``.

Purely additive: no existing table or column is touched.

Revision ID: 202609260000
Revises: 202609240001
Create Date: 2026-09-26
"""
from alembic import op


revision: str = "202609260000"
down_revision: str = "202609240001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE studio_feedback_category_enum AS ENUM (
            'inaccurate', 'missing_content', 'slow_or_buggy', 'misrouted'
        )
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS studio_feedback (
            feedback_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            thread_id TEXT NOT NULL,
            message_id TEXT NOT NULL,
            helpful BOOLEAN NOT NULL,
            category studio_feedback_category_enum,
            detail TEXT,
            routed_skill_id UUID REFERENCES skill(skill_id),
            routed_skill_name TEXT,
            correct_skill_id UUID REFERENCES skill(skill_id),
            correct_skill_name TEXT,
            submitted_by_email TEXT NOT NULL,
            submitted_by_user_id TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )

    # The thread-history endpoint's per-message feedback lookup (BTGAI-3415's
    # "show prior feedback on reload" requirement) filters on this pair directly.
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_studio_feedback_thread_message "
        "ON studio_feedback (thread_id, message_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_studio_feedback_thread_message")
    op.execute("DROP TABLE IF EXISTS studio_feedback")
    op.execute("DROP TYPE IF EXISTS studio_feedback_category_enum")
