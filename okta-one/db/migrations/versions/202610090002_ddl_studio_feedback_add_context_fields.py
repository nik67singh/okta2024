"""add context fields to studio_feedback (BTGAI-3294)

Adds the fields the observability Feedback tab needs so it can be served
entirely from Studio's own ``studio_feedback`` table instead of okta-one's
middleware ``feedback`` table: ``question``, ``answer``, ``source_docs``,
``run_id``, ``channel``, ``updated_at``.

All nullable except ``updated_at`` — existing rows predate these fields and
have none of this data to backfill, but ``updated_at`` gets a ``now()``
default (see below) rather than being left null for pre-existing rows.

``source_docs`` is JSONB, not the middleware table's flattened ``TEXT[]``
of citation URIs: that table drops each source's ``title`` on write
(``api/src/app/services/feedback_service.py``'s own comment calls this out
as a known loss), and since this is a brand-new column with no legacy
shape to match, it stores the full ``{uri, title}`` list instead of
repeating that loss.

``channel`` has no enum/constraint (unlike ``category``) because, unlike
the middleware table where multiple real channels exist, Studio's
feedback handler only ever writes one literal value (``"studio"``) at
submission time — a constraint would be enforcing an invariant the
application already guarantees by construction, not guarding against
real input variance.

``updated_at`` does not change this table's append-only semantics (a
resubmission on the same message still inserts a new row rather than
updating one) — it is simply a column defaulted to ``now()`` so every row
has a non-null value, equal to ``created_at`` on insert, per product
decision rather than reintroducing in-place updates.

Purely additive: no existing column or constraint is touched.

Revision ID: 202610090002
Revises: 202610090001
Create Date: 2026-10-09
"""
from typing import Sequence, Union

from alembic import op

revision: str = "202610090002"
down_revision: Union[str, None] = "202610090001"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE studio_feedback
            ADD COLUMN IF NOT EXISTS question TEXT,
            ADD COLUMN IF NOT EXISTS answer TEXT,
            ADD COLUMN IF NOT EXISTS source_docs JSONB,
            ADD COLUMN IF NOT EXISTS run_id TEXT,
            ADD COLUMN IF NOT EXISTS channel TEXT,
            ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        """
    )
    # GET /api/eval/feedback (BTGAI-3294) always filters on created_at and, when scoped
    # to specific skills, on routed_skill_name too — skill-leading since the RBAC-scoped
    # case (a non-super-admin caller) is the common one, with created_at ordering the
    # feedback_id-tie-broken DESC scan within each skill.
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_studio_feedback_skill_created_at "
        "ON studio_feedback (routed_skill_name, created_at DESC, feedback_id DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_studio_feedback_skill_created_at")
    op.execute(
        """
        ALTER TABLE studio_feedback
            DROP COLUMN IF EXISTS question,
            DROP COLUMN IF EXISTS answer,
            DROP COLUMN IF EXISTS source_docs,
            DROP COLUMN IF EXISTS run_id,
            DROP COLUMN IF EXISTS channel,
            DROP COLUMN IF EXISTS updated_at
        """
    )
